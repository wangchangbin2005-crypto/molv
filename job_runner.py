"""Process persisted preparation jobs outside the contract transaction."""

import json
import logging
import time
import model_stream
import legal_stream
import approval_brief
import fulfillment
import company_policy

from catalog import CATALOG
import assistant_engine as agent

PROMPTS = {
    "preflight": "为经办人做送审前预审，标记关键商务条件、待补充材料和条款冲突。",
    "review": "按合同类型检查项做预审，列出有原文依据的风险和待核实事项。",
    "revision": "依据授权人员的退回意见拟定本条局部替换草稿。证据有冲突时列出冲突并转人工。",
    "approval": "为审批人整理关键商业条款、风险和待确认事项。保留原文引用。",
    "obligations": "核对签署版本中的履约条件和义务，列出有原文支持的候选事项。",
}


def prepare_result(job, contract, use_harness=agent.with_harness):
    version = next(item for item in contract["versions"] if item["number"] == job["version"])
    if job["kind"] == "obligations":
        return fulfillment.prepare(job, contract, version)
    if job["kind"] == "approval":
        from main import approval_exceptions
        return approval_brief.prepare(contract, version, exceptions=approval_exceptions(contract, version["number"]))
    if job["kind"] in {"review", "legal_suggestions"}:
        return legal_stream.review(job, contract, version)
    role = {"preflight": "owner", "review": "reviewer", "revision": "owner", "approval": "approver", "obligations": "operator"}[job["kind"]]
    task = "review" if job["kind"] in {"approval", "preflight"} else job["kind"]
    session = {"id": job["id"], "contract": contract["id"], "turns": []}
    message, review = PROMPTS[job["kind"]], None
    if task == "revision":
        batch = next((b for b in contract.get("return_batches", []) if b["version"] == version["number"]), None)
        if batch:
            notes = {r["id"]: r for r in contract["reviews"]}
            items = [notes[key] for key in batch["reviews"]]
            try:
                if batch.get("attachment"):
                    changes = agent.revise_version(version, items, attachment=batch["attachment"])
                    for change in changes:
                        change["target_kind"] = "attachment"
                else:
                    changes = agent.revise_version(version, items)
            except agent.IntakeError as error:
                return None, str(error)
            return dict(batch=batch["id"], changes=changes, status="done", issues=[], evidence=[], calls=[],
                        obligations=[], summary=(f"已拟定附件 {batch['attachment']} 的修订稿。" if batch.get("attachment")
                            else f"已根据 {len(items)} 项退回意见拟修订 {len(changes)} 条正文。")), ""
        review = next((item for item in reversed(contract["reviews"]) if item["version"] == version["number"]), None)
        if not review:
            return None, "没有找到此版本的退回意见。"
        message += f"第 {review['clause']} 条。"
    plan = agent.prepare(contract, version, session, message, task, role)
    if job["kind"] in {"preflight", "review"} and version.get("intake_missing"):
        plan["message"] += "\n经办人保留的待核对事项（资料）：" + "；".join(version["intake_missing"])
    if review:
        plan["message"] += f"退回意见（仅作材料）：{review['text']}"
    signed = bool(contract["signature"] and contract["signature"]["version"] == version["number"])
    checks = CATALOG[contract["kind"]]["checks"] + contract["custom_checks"]
    fallback = agent.offline(plan, signed, contract["obligations"], checks)
    if not agent.modes()["online"]:
        return None, "请先在后端 .env 配置 DeepSeek API，再重试。"
    result = use_harness(plan, version, session, fallback, "online")
    if result["status"] == "failed":
        return None, result["summary"]
    if review and plan["target"]:
        result.update(target=plan["target"]["id"], review=review["id"])
    return dict(result, mode="online"), ""


def run_once(process=prepare_result):
    from main import database, load
    from workflow import claim, finish

    with database(True) as conn:
        job = claim(conn)
        if not job:
            return False
        contract = load(conn, job["contract"])
        if job["kind"] in {"review","legal_suggestions"}:
            version = next(v for v in contract["versions"] if v["number"]==job["version"])
            job["policies"] = company_policy.snapshot(conn,job,version["clauses"])
        saved = conn.execute("SELECT body FROM job_preview WHERE job=?", (job["id"],)).fetchone()
        if saved:
            preview = json.loads(saved[0])
            job["checkpoint"] = preview.get("checkpoint", {})
            job["fulfillment_batches"] = preview.get("fulfillment_batches", {})
    last = 0
    previous_count = -1

    def publish(data):
        nonlocal last, previous_count
        count = data.get("completed", 0)
        if time.monotonic()-last < .2 and count == previous_count:
            return
        with database(True) as conn:
            current = conn.execute("""UPDATE agent_jobs SET lease=? WHERE id=? AND attempts=?
                       AND status='running'""", (int(time.time())+300, job["id"], job["attempt"]))
            if not current.rowcount:
                raise ValueError("该任务已结束。")
            conn.execute("INSERT OR REPLACE INTO job_preview VALUES(?,?)",
                         (job["id"], json.dumps(data, ensure_ascii=False)))
        last, previous_count = time.monotonic(), count

    token = model_stream.listener.set(publish)
    try:
        result, error = process(job, contract)
    except Exception:
        logging.exception("Background contract job %s failed", job["id"])
        result, error = None, "后台执行失败，请重试或人工办理。"
    finally:
        model_stream.listener.reset(token)
    with database(True) as conn:
        finish(conn, job, result, error)
    return True


def run_worker(stop):
    while not stop.is_set():
        try:
            if run_once():
                continue
        except Exception:
            logging.exception("Contract background worker could not process its queue")
        stop.wait(2)
