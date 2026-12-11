"""Dialogue planning and evidence binding for the contract assistant."""
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlparse
import company_policy
import model_settings
import model_stream
import harness_stream
from contract_prompt import build as build_prompt

PROMPT = Path(__file__).with_name("agent_system.md")
TOPICS = ("验收", "付款", "交付", "续约", "授权", "到期", "期限", "费用", "开通", "里程碑", "知识产权")
log = logging.getLogger("uvicorn.error")


class IntakeError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def diagnose_intake_failure(completed):
    diagnostic = completed.stderr.casefold()
    for marker, status, message in (
        (r"\b402\b|insufficient balance", 402, "DeepSeek 余额不足，请补充余额后重试"),
        (r"\b40[13]\b|invalid api key|authentication failed", 502, "DeepSeek 拒绝了当前密钥，请检查后端 .env"),
        (r"\b429\b|rate.limit", 503, "DeepSeek 正在限流，请稍后重试"),
        (r"model.{0,25}(does not exist|not found|unsupported)|unsupported model", 502, "DeepSeek 不支持当前模型，请检查 .env 中的 DSH_MODEL"),
        (r"certificate|dns|connection refused|connect timeout", 502, "Harness 无法连接 DeepSeek，请检查网络"),
    ):
        if re.search(marker, diagnostic):
            return IntakeError(status, message)
    return IntakeError(502, "Harness 执行失败，请查看后端日志后重试")


def intent(message, session, requested):
    if requested:
        return requested
    if re.match(r"^(?:请\s*|帮我\s*|麻烦\s*)?(?:对.{1,16}?)?(?:做(?:一次|一下)?|进行|开始|重新|跑一次)?"
                r"\s*(?:送审前)?(?:预审|复审|审查|审核|审一审|审一下)(?!的?依据|的?结果|是什么)", message):
        return "review"
    if re.search(r"履约|整理.{0,12}待办|提取.{0,12}义务", message):
        return "obligations"
    if re.search(r"修改|修订|只改|改成|改为|diff|改写", message, re.I):
        return "revision"
    if re.search(r"依据|并排|为什么|在哪|原文|这条|上一条", message):
        return "answer"
    if re.search(r"预审|审查|风险|风险点|审核|哪里有问题", message):
        return "review"
    return "answer"


def references(text):
    return {item.casefold() for item in re.findall(r"附件\s*([A-Za-z0-9]+)", text)}


def ev(row, kind="clause"):
    return dict(kind=kind, id=row["id"], title=row["heading"], text=row["text"])


def locate(message, version, prior):
    ids = set(re.findall(r"第\s*([0-9]+)\s*条", message))
    topics = [topic for topic in TOPICS if topic in message]
    clauses = version["clauses"]
    if ids:
        return [row for row in clauses if row["id"] in ids]
    if topics:
        return [row for row in clauses if any(topic in row["heading"] or topic in row["text"] for topic in topics)]
    if prior and re.search(r"这|上次|刚才|依据|附件|继续|确认", message):
        ids = {row["id"] for row in prior.get("evidence", []) if row["kind"] == "clause"}
        if ids:
            return [row for row in clauses if row["id"] in ids]
    return []


def prepare(contract, version, session, message, requested, actor):
    prior = next((turn for turn in reversed(session["turns"]) if turn.get("evidence")), None)
    task = intent(message, session, requested)
    followup = task != "review" or re.search(r"上一条|这条|该条|上个风险|刚才那条", message)
    rows = locate(message, version, prior if followup else None)
    if task in {"review", "obligations"} and not rows and not re.search(r"第\s*\d+\s*条", message):
        rows = version["clauses"]
    if task == "revision" and len(rows) > 1:
        heading_matches = [row for row in rows if re.search(r"只改.{0,8}" + re.escape(row["heading"][:2]), message)]
        if len(heading_matches) == 1:
            rows = heading_matches
        else:
            rows = []
    if task == "revision" and not rows and not re.search(r"第\s*\d+\s*条", message):
        matching = [review for review in contract["reviews"] if review["version"] == version["number"]]
        if len(matching) == 1:
            rows = [row for row in version["clauses"] if row["id"] == matching[0]["clause"]]
    ids = {row["id"] for row in rows}
    allowed_attachments = set().union(*(references(row["text"]) for row in rows))
    named = references(message) - allowed_attachments
    if named:
        for row in version["clauses"]:
            if references(row["text"]) & named and task != "revision":
                if row["id"] not in ids:
                    rows.append(row)
                    ids.add(row["id"])
                allowed_attachments |= references(row["text"])
    attachments = [row for row in version["attachments"] if row["id"].casefold() in allowed_attachments]
    missing = sorted(allowed_attachments - {row["id"].casefold() for row in attachments})
    original = rows[0] if task == "revision" and rows else None
    explicit = re.search(r"(?:改为|改成|改写为|修订为|替换为)[：:\s]*[“「\"](.+?)[”」\"]", message, re.S)
    agreed = next((run for run in reversed(contract["runs"]) if original and run.get("resolution_at")
                   and run["version"] == version["number"] and run["clause"] == original["id"]
                   and run["status"] in {"ready", "accepted"}), None)
    confirmed = next((item["guidance"] for item in reversed(contract["reviews"])
                      if original and item["version"] == version["number"] and item["clause"] == original["id"]
                      and item.get("guidance")), None)
    return dict(task=task, actor=actor, message=message, rows=rows[:24], attachments=attachments[:12],
                missing=missing, target=original, explicit=explicit[1].strip() if explicit else "",
                agreed=agreed["proposal"] if agreed else "", confirmed=confirmed)


def offline(plan, signed, obligations, checks):
    task, rows, attachments = plan["task"], plan["rows"], plan["attachments"]
    evidence = [ev(row) for row in rows] + [ev(row, "attachment") for row in attachments]
    tools = [dict(tool="定位条款", outcome="、".join(row["id"] for row in rows))] if rows else []
    if attachments:
        tools.append(dict(tool="读取引用附件", outcome="、".join(row["id"] for row in attachments)))
    missing = ["未读取到附件 " + item.upper() for item in plan["missing"]]
    issues, replacement = [], ""
    conflict = any("即视为验收通过" in row["text"] for row in rows) and any(
        "方视为验收通过" in row["text"] for row in attachments)
    if task == "obligations":
        summary = "已根据当前签署版整理可核对的履约事项。" if signed else "请先登记签署，或切换到已登记的签署版本。"
        if not signed:
            evidence, tools = [], []
    elif not rows:
        summary = "请指定条款编号或关注点，例如「第 3 条验收条件」。当前没有定位到可以引用的原文。"
    elif task == "review":
        if conflict:
            issues.append(dict(issue="正文与附件的验收标准不一致", impact="可能出现付款条件是否已满足的争议",
                               advice="请法务确认以哪一条为准，并同步修改正文与引用口径。"))
        if missing:
            issues.append(dict(issue="相关附件材料缺失", impact="无法完整核对合同条件", advice="补齐附件后复核。"))
        summary = "已发现需要复核的事项，原文依据见下方。" if issues else "已定位相关原文，请对照类型检查项进行人工复核。"
    elif task == "revision":
        replacement = plan["agreed"] or plan["explicit"]
        if missing or (conflict and not plan["agreed"]):
            replacement = ""
        summary = "已生成可确认的条款草稿。" if replacement else "请法务确认条款口径后，再由经办人采纳 Diff。"
    else:
        summary = "在当前版本定位到以下依据。"
        if conflict:
            summary += " 正文将收到报告视为通过，附件另要求测试及签署验收报告，请确认适用口径。"
    waiting = not rows or bool(missing) or bool(task == "revision" and not replacement) or (task == "obligations" and not signed)
    return dict(summary=summary, evidence=evidence, calls=tools, issues=issues, missing=missing,
                proposal=replacement, status="waiting" if waiting else "done",
                obligations=obligations if task=="obligations" and signed else [],
                checks=checks if task=="review" else [], conflict=conflict)


def modes():
    endpoint = urlparse(os.environ.get("DEEPSEEK_BASE_URL", ""))
    fixture = endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
    ready = bool(model_settings.configuration()[0] and model_settings.sdk_available())
    return {"online": ready and not fixture, "fixture": ready and fixture}


def draft_contract(kind, title, party, brief):
    root = Path(__file__).parent
    request = {"id": "new-contract-draft", "purpose": "draft", "draft": {
        "合同类型": kind, "标题": title, "相对方": party, "已知要求": brief,
    }}
    with TemporaryDirectory(prefix="contract-draft-") as directory:
        source = Path(directory) / "input.json"
        source.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
        run = subprocess.run([sys.executable, str(root / "harness_worker.py"), str(source)],
                             cwd=directory, env=model_settings.runtime_environment(), capture_output=True,
                             check=True, timeout=90, encoding="utf-8")
    response = json.loads(run.stdout)
    if response["finish"] not in {"stop", "completed", "end_turn", None}:
        raise ValueError("incomplete draft")
    output = json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", response["text"]))
    draft = output["text"].strip()
    if not draft or len(draft) > 50000:
        raise ValueError("invalid draft")
    return draft


def run_intake_task(purpose, inputs, validate):
    root = Path(__file__).parent
    request = {"id": "contract-" + purpose, "purpose": purpose, "input": dict(inputs)}
    for attempt in range(2):
        request["input"]["compact"] = bool(attempt)
        if model_stream.listener.get() and not os.environ.get("DEEPSEEK_BASE_URL"):
            content = ""
            last = 0
            import time
            try:
                for chunk in model_stream.completion(build_prompt(request).removesuffix(json.dumps(request["input"], ensure_ascii=False)).rstrip(), request["input"]):
                    content += chunk
                    if time.monotonic()-last > .15:
                        model_stream.preview(model_stream.readable(content))
                        last = time.monotonic()
            except ValueError as exc:
                raise IntakeError(502, str(exc)) from exc
            try:
                return validate(json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", content)))
            except (TypeError, ValueError, KeyError) as exc:
                log.warning("Invalid %s output: %s", purpose, type(exc).__name__)
                if attempt:
                    raise IntakeError(502, "生成文本未通过条款或格式校验，请重试。") from exc
                request["input"]["format_feedback"] = str(exc) if isinstance(exc, ValueError) else "缺少必填字段"
                model_stream.preview("正在重新核对输出格式…")
                continue
        try:
            with TemporaryDirectory(prefix="contract-intake-") as directory:
                path = Path(directory) / "input.json"
                path.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
                run = subprocess.run([sys.executable, str(root / "harness_worker.py"), str(path)],
                    cwd=directory, env=model_settings.runtime_environment(), capture_output=True,
                    timeout=90, encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired as exc:
            log.warning("Contract intake: Harness request timed out")
            raise IntakeError(504, "DeepSeek 起草超时，请缩短需求描述后重试") from exc
        except OSError as exc:
            log.warning("Contract intake: could not start Harness (%s)", type(exc).__name__)
            raise IntakeError(502, "无法启动合同 Harness，请检查后端运行环境") from exc
        if run.returncode:
            error = diagnose_intake_failure(run)
            log.warning("Contract intake: Harness exit=%s status=%s detail=%s", run.returncode, error.status, error)
            raise error
        try:
            response = json.loads(run.stdout)
            if response["finish"] not in {"stop", "completed", "end_turn", None}:
                raise ValueError("incomplete response")
            result = json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", response["text"]))
            return validate(result)
        except (ValueError, TypeError, KeyError) as exc:
            log.warning("Contract intake: model response invalid (%s), attempt %s/2", type(exc).__name__, attempt + 1)
    raise IntakeError(502, "智能体未返回可核对的结果，请稍后重试")


def intake(mode, brief, source, policies=(), attachments=(), our_role="", skill=None):
    import contract_skills
    def validate(result):
        if (not all(isinstance(result[key], str) for key in ("title", "party", "kind", "text"))
                or not isinstance(result["missing"], list) or mode == "draft" and not result["text"].strip()):
            raise ValueError("invalid draft schema")
        sources = {row["id"]:row for row in attachments}
        citations = []
        refs = result.get("attachment_citations", [] if not attachments else None)
        if not isinstance(refs, list):
            raise ValueError("附件引用清单缺失")
        for ref in refs:
            row = sources.get(str(ref["id"]))
            quote = ref["quote"]
            if not row or not isinstance(quote, str) or not quote.strip() or quote not in row["text"]:
                raise ValueError("附件引用与材料不匹配")
            citations.append(dict(id=row["id"], heading=row["heading"], quote=quote))
        return dict(result,attachment_citations=citations,policy_sources=company_policy.references(result,policies))
    return run_intake_task("intake", dict(mode=mode, our_role=our_role, brief=brief, source=source, attachments=attachments, company_policies=policies, skill_prompt=contract_skills.draft_prompt_section(skill)), validate)


def refine_intake(inputs):
    clauses = {c["id"]: c["text"] for c in inputs["clauses"]}

    def validate(result):
        question = result["question"]
        if not isinstance(question, str) or len(question) > 1200:
            raise ValueError("invalid clarification")
        if question.strip():
            return {"question": question.strip()}
        clause, before, after = (result[k] for k in ("clause", "before", "after"))
        if (clause not in clauses or not isinstance(before, str) or not before.strip()
                or clauses[clause].count(before) != 1 or not isinstance(after, str)
                or not after.strip() or len(after) > 6000 or after.strip() == before.strip()):
            raise ValueError("invalid local replacement")
        return dict(question="", clause=clause, before=before, after=after.strip(),
                    policy_sources=company_policy.references(result,inputs.get("company_policies",[])))

    return run_intake_task("refine", inputs, validate)


def revise_version(version, reviews, attachment=None):
    # Short references are local to the immutable return batch.
    items = {str(i): r for i, r in enumerate(reviews, 1)}
    targets = [a for a in version["attachments"] if a["id"] == attachment] if attachment else version["clauses"]
    clauses = {c["id"]: c["text"] for c in targets}

    def validate(result):
        changes, covered, targets = [], set(), set()
        for patch in result["changes"]:
            target = patch["clause"]
            refs = patch["items"]
            if target not in clauses or target in targets or not isinstance(refs, list) or not refs:
                raise ValueError("invalid batch target")
            if any(ref not in items or items[ref]["clause"] not in ("", target) for ref in refs):
                raise ValueError("change outside legal scope")
            proposal = patch["text"].strip() if isinstance(patch["text"], str) else ""
            if not proposal or proposal == clauses[target].strip() or len(proposal) > 100000:
                raise ValueError("empty or unchanged clause")
            targets.add(target)
            covered.update(refs)
            changes.append(dict(clause=target, text=proposal, reviews=[items[r]["id"] for r in refs]))
        if covered != set(items):
            raise ValueError("not all return notes addressed")
        return changes

    return run_intake_task("batch_revision", dict(version=version["number"], clauses=version["clauses"],
        editable_attachment=attachment, attachments=version["attachments"], items=[dict(id=key, clause=r["clause"], note=r["text"])
        for key, r in items.items()]), validate)


def split_contract(text):
    starts = list(re.finditer(r"(?m)^[ \t]*(第[零〇一二三四五六七八九十百\d]+条)(?![之\d])[ \t]*[、.．:：]?[ \t]*(.*)$", text))
    rows = []
    if not starts:
        return [dict(id="1", heading="合同正文", text=text.strip())]
    if intro := text[:starts[0].start()].strip():
        rows.append(dict(id="0", heading="合同前文", text=intro))
    for index, mark in enumerate(starts):
        end = starts[index + 1].start() if index + 1 < len(starts) else len(text)
        heading = mark[2].strip()
        body = text[mark.end():end].strip()
        if not body:
            rows.append(dict(id=str(index + 1), heading=mark[1], text=heading or mark[1]))
        else:
            rows.append(dict(id=str(index + 1), heading=(heading or mark[1])[:200], text=body))
    return rows


def with_harness(plan, version, session, fallback, mode):
    result = dict(fallback, evidence=[], calls=[], issues=[], proposal="", obligations=[], status="failed")
    if not modes().get(mode):
        return dict(result, summary="所选运行模式未配置。请切换模拟回放或配置对应模型端点。")
    request = {
        "id": f"dialog-{session['id']}-{len(session['turns'])}",
        "purpose": "dialogue",
        "version": {"number": version["number"], "clauses": plan["rows"], "attachments": plan["attachments"]},
        "context": {"contract": session["contract"], "version": version["number"], "task": plan["task"],
                    "actor": plan["actor"], "message": plan["message"],
                    "last_result": session["turns"][-1]["summary"][:800] if session["turns"] else "",
                    "target": plan["target"]["id"] if plan["target"] else None,
                    "reviewer_text": plan["agreed"], "confirmed_source": plan.get("confirmed"), "checks": fallback["checks"]},
    }
    root = Path(__file__).parent
    with TemporaryDirectory(prefix="contract-dialogue-") as directory:
        source = Path(directory) / "input.json"
        source.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
        try:
            with harness_stream.environment(model_settings.runtime_environment()) as runtime_env:
                run = subprocess.run([sys.executable, str(root / "harness_worker.py"), str(source)],
                                     cwd=directory, env=runtime_env, capture_output=True,
                                     check=True, timeout=90, encoding="utf-8")
            response = json.loads(run.stdout)
            events = json.loads(source.with_name("calls.json").read_text(encoding="utf-8"))
            result["calls"] = [dict(tool=x["tool"], outcome=x["outcome"]) for x in events]
            result["runtime_session"] = response["session"]
            if response["finish"] not in {"stop", "completed", "end_turn", None}:
                raise ValueError("incomplete turn")
            output = json.loads(re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", response["text"]))
            observed = {}
            for event in events:
                if event.get("ok") and event.get("evidence"):
                    hit = event["evidence"]
                    observed[(hit["kind"], hit["id"])] = hit
            citations = {(x["kind"], x["id"]) for x in output["citations"]}
            if not citations or not citations.issubset(observed):
                raise ValueError("citations not observed")
            evidence = [item for key, item in observed.items() if key in citations]
            if not isinstance(output["summary"], str) or not output["summary"].strip():
                raise ValueError("empty response")
            needs_review = bool(output["needs_review"]) or bool(plan["missing"])
            proposal = ""
            if plan["task"] == "revision":
                target = plan["target"]
                confirmed = plan.get("confirmed")
                if (target is None or ("clause", target["id"]) not in citations or
                        (references(target["text"]) and not any(x["kind"] == "attachment" for x in evidence))
                        or (confirmed and (confirmed["kind"], confirmed["id"]) not in citations)
                        or (fallback["conflict"] and not (plan["agreed"] or confirmed))):
                    needs_review = True
                if not needs_review:
                    proposal = plan["agreed"] or output["replacement"].strip()
                    needs_review = not proposal or len(proposal) > 100000
            issues = [dict({k: str(x[k])[:500] for k in ("issue", "impact", "advice")},
                           clause=x.get("clause") if isinstance(x.get("clause"), str) and ("clause", x["clause"]) in citations else None)
                      for x in output["issues"][:12]]
            extracted = None
            if plan["task"] == "obligations" and isinstance(output.get("obligations"), list):
                extracted = []
                for item in output["obligations"][:30]:
                    clause, quote, kind = item["clause"], item["quote"].strip(), item["kind"].strip()
                    hit = observed.get(("clause", clause))
                    if hit and ("clause", clause) in citations and quote and quote in hit["text"] and kind:
                        extracted.append(dict(clause=clause, quote=quote[:600], kind=kind[:100]))
                if output["obligations"] and not extracted:
                    raise ValueError("no obligations with valid evidence")
            result.update(summary=output["summary"][:4000], evidence=evidence, issues=issues,
                          proposal="" if needs_review else proposal, status="waiting" if needs_review else "done",
                          missing=fallback["missing"] + [str(x)[:300] for x in output["missing"][:10]],
                          obligations=[x for x in fallback["obligations"] if ("clause", x["clause"]) in citations],
                          extracted=extracted)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError):
            result.update(summary="Harness 执行失败、超时或没有返回可核验的证据。可以重试、补充材料或交由人工处理。")
    return result
