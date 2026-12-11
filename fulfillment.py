"""Extract proposed obligations from signed material. Commands own every business transition."""
from datetime import date, datetime, timedelta
import hashlib
import json
import re

import model_settings
import model_stream


INSTRUCTION = """你是合同履约负责人的材料助手。输入均为已签署版资料。
找出仍需主动按期执行的履约义务（如交付、部署、验收/终验、开具/收齐发票、付款、周期巡检、工单响应、质保维护、续约/到期提醒），覆盖正文和附件。
不要将背景说明、定义、保密声明、知识产权权属声明、违约金/赔偿/免责、争议解决或管辖条款当作常规履约待办。分期交付或付款分别列出。
若付款以收齐/收到发票为前提，请将「收齐发票」单独列为一项候选义务以便关联前置关系。
每段签署原文带有 ref 标记。输出 JSON 对象 {"items":[{"ref":"S1","kind":"简明事项名称"}]}。
每项只能选择本组中直接支持该义务的原文标记，不要抄写引文、猜测编号或添加材料中没有的义务。
同一句包含周期巡检与工单响应时拆成两项，一项只对应一种触发条件；同一义务跨条重复时优先采用具体约定。交付、验收、付款可用标准名称。没有可执行事项返回空列表。"""


def batches(version):
    batch, size = [], 0
    for source_kind, field in (("clause", "clauses"), ("attachment", "attachments")):
        for source in version[field]:
            body = source["text"]
            while body:
                cut = min(8000, len(body))
                if cut < len(body):
                    boundary = max(body.rfind(mark, 4000, cut) for mark in ("。", "\n", "；"))
                    if boundary >= 0:
                        cut = boundary + 1
                segment, body = body[:cut], body[cut:]
                if batch and (size + len(segment) > 8000 or len(batch) >= 8):
                    yield batch
                    batch, size = [], 0
                batch.append(dict(source_kind=source_kind, clause=source["id"], heading=source["heading"], text=segment))
                size += len(segment)
    if batch:
        yield batch


def prepare(job, contract, version, generate=None):
    if (contract.get("signature") or {}).get("version") != version["number"] or contract["status"] != "signed":
        return None, "签署版本已变化，请刷新履约工作台。"
    generate = generate or model_stream.completion
    groups = list(batches(version))
    saved = dict(job.get("fulfillment_batches", {}))
    extracted = []
    unresolved = 0
    try:
        for index, group in enumerate(groups):
            key = str(index)
            if key not in saved:
                def progress():
                    model_stream.preview(f"正在核对签署材料（第 {index+1} / {len(groups)} 组）",
                                         fulfillment_batches=saved)
                progress()
                sources = {}
                for material in group:
                    for sentence in re.findall(r"[^。！？\n]+[。！？]?", material["text"]):
                        if sentence.strip():
                            ref = "S" + str(len(sources) + 1)
                            sources[ref] = dict(source_kind=material["source_kind"], clause=material["clause"],
                                                heading=material["heading"], text=sentence.strip())
                prompt = [dict(ref=ref, **material) for ref, material in sources.items()]
                def extract(instruction):
                    parts = []
                    for part in generate(instruction, prompt):
                        parts.append(part)
                        progress()
                    items = json.loads("".join(parts))["items"]
                    if not isinstance(items, list):
                        raise ValueError("候选清单格式有误，请重试。")
                    return items

                checked = []
                invalid = 0
                for row in extract(INSTRUCTION):
                    ref = row.get("ref") if isinstance(row, dict) else None
                    kind = row.get("kind") if isinstance(row, dict) else None
                    material = sources.get(ref) if isinstance(ref, str) else None
                    if material is None or not isinstance(kind,str) or not 0 < len(kind.strip()) <= 100:
                        invalid += 1
                        continue
                    checked.append(dict(kind=kind.strip(), quote=material["text"],
                                        source_kind=material["source_kind"], clause=material["clause"]))
                saved[key] = dict(items=checked, unresolved=invalid)
                model_stream.preview(f"已核对 {index+1} / {len(groups)} 组签署材料", completed=index+1, fulfillment_batches=saved)
            batch = saved[key]
            if isinstance(batch, list):  # Checkpoints produced by the previous extractor
                extracted.extend(batch)
            else:
                extracted.extend(batch["items"])
                unresolved += batch["unresolved"]
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
        return None, "履约提取格式不完整，可重试或手工核对。"
    except ValueError as exc:
        return None, str(exc)
    unique = {tuple(r[k] for k in ("source_kind","clause","kind","quote")): r for r in extracted}
    if unresolved and not unique:
        model_stream.preview("未定位到有效依据，可重新提取。", fulfillment_batches={})
        return None, "本次候选项均缺少有效原文编号，可重新提取或手工补录。"
    return dict(status="done", mode="online", summary=f"已核对全部签署材料，提取 {len(unique)} 项候选义务。",
                audit_meta=dict(model=model_settings.configuration()[1],
                                prompt_hash=hashlib.sha256(INSTRUCTION.encode()).hexdigest()[:12]),
                unresolved=unresolved, extracted=list(unique.values()), issues=[], calls=[], evidence=[], obligations=[]), ""


def parent_ids(item):
    return [key for key in [item.get("after"), *item.get("additional_parents", [])] if key]


def obligation_type(name):
    for category, terms in (
        ("付款", ("付款","支付","结算款","尾款","首期款","首款")),
        ("验收", ("验收","复验","终验","初验","预验","验货")),
        ("交付", ("交付","交货","部署")),
    ):
        if any(term in name for term in terms):
            return category
    return name


def quoted_terms(material, quote, kind):
    """Only infer values attributable to this duty; keep the supporting sentence."""
    amount = due = extra = ""
    money = r"(?:人民币|[¥￥])\s*([0-9][0-9,]*(?:\.\d+)?)\s*元"
    if obligation_type(kind) == "付款" and not re.search(r"违约金|保证金|上限|罚款|赔偿|[%％]|百分之|按比例", quote):
        amounts = re.findall(money, quote)
        if len(amounts) == 1:
            amount = amounts[0]
        elif not amounts and material.count(quote) == 1 and len(re.findall(money,material)) == 1:
            preceding = re.findall(r"[^。！？；\n]+[。！？；]?", material.split(quote,1)[0])
            prior = preceding[-1].strip() if preceding else ""
            # A total alone cannot establish an installment amount.
            if (re.fullmatch(r"(?:本款|甲方|本期)?应付"+money+r"[。；]?", prior)
                    and not re.search(r"分期|首款|首期|尾款|预付|%|％",material)):
                extra, amount = prior, re.search(money,prior)[1]
    date_token = r"(20\d{2})年(\d{1,2})月(\d{1,2})日"
    dates = re.findall(date_token,quote)
    due_marker = r"(?:截止(?:日期)?|不迟于|最迟(?:于)?|到期日)(?:为|至|是|在|于|至于)?[ ：:]*" + date_token
    if len(dates)==1 and (re.search(due_marker,quote) or re.search(date_token+r"(?:之)?前",quote)):
        try:
            due = date(*map(int,dates[0])).isoformat()
        except ValueError:
            pass
    return amount,due,extra


def validate_parent(items, item_id, parent_id):
    by_id = {x["id"]: x for x in items}
    pending, seen = [parent_id], set()
    while pending:
        key = pending.pop()
        if key == item_id or key not in by_id:
            return False
        if key not in seen:
            seen.add(key)
            pending.extend(parent_ids(by_id[key]))
    return True


def plan_dates(value, mode):
    if mode not in ("once","weekly","ticket"):
        raise ValueError("办理方式无效")
    if mode == "once":
        return {}
    try:
        end = date.fromisoformat(value["service_end"])
        if mode == "weekly":
            first = date.fromisoformat(value["first_due"])
            if first>end:
                raise ValueError()
            return dict(mode=mode,service_end=end.isoformat(),next_due=first.isoformat())
    except (KeyError, ValueError, TypeError):
        raise ValueError("请核对签署材料并填写有效的服务日期")
    return dict(mode=mode,service_end=end.isoformat())


def record_ticket(item, value):
    ref = value.get("ticket")
    if not isinstance(ref,str) or not 0<len(ref.strip())<=120:
        raise ValueError("请填写工单编号")
    if any(h.get("ticket")==ref.strip() for h in item["history"]):
        raise ValueError("该工单已经登记")
    try:
        received = datetime.fromisoformat(value["received"])
        responded = datetime.fromisoformat(value["responded"])
        now = datetime.now().astimezone()
        if (received.tzinfo is None or responded.tzinfo is None or received>responded or responded>now
                or received.astimezone().date()>date.fromisoformat(item["service_end"])):
            raise ValueError()
    except (TypeError, KeyError, ValueError):
        raise ValueError("请核对工单时间，响应须在接单后且不能晚于当前时间")
    return dict(ticket=ref.strip(), received=received.isoformat(),responded=responded.isoformat(),
                event="登记工单响应", proof=ref.strip(), minutes=int((responded-received).total_seconds()//60))
