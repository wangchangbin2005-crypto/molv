"""Deterministic rule-based contract pre-checks to cross-verify LLM findings (vague wording, amount casing mismatch, deposit wording, date inversions, placeholders)."""
import re
from datetime import date

VAGUE_TERMS = ("及时", "尽快", "合理范围内", "原则上", "适时", "视情况", "妥善处理", "另行协商", "双方另行约定")
PLACEHOLDER_RE = re.compile(r"【[^】]*(?:待确认|待核实|待填写|待补充|业务确认)[^】]*】|_{3,}")

CN_DIGITS = {"零": 0, "〇": 0, "壹": 1, "一": 1, "贰": 2, "二": 2, "两": 2, "叁": 3, "三": 3,
             "肆": 4, "四": 4, "伍": 5, "五": 5, "陆": 6, "六": 6, "柒": 7, "七": 7,
             "捌": 8, "八": 8, "玖": 9, "九": 9}
CN_SMALL = {"拾": 10, "十": 10, "佰": 100, "百": 100, "仟": 1000, "千": 1000}
CN_BIG = {"万": 10_000, "亿": 100_000_000}


def parse_cn_amount(text: str):
    """Parse Chinese uppercase/lowercase currency amount like 壹拾贰万元整 -> 120000.0."""
    body = text.replace("整", "").replace("正", "").strip()
    if not body:
        return None
    parts = re.split(r"[元圆]", body, maxsplit=1)
    int_part = parts[0]
    dec_part = parts[1] if len(parts) > 1 else ""
    total = 0
    section = 0
    num = 0
    seen = False
    for ch in int_part:
        if ch in CN_DIGITS:
            num = CN_DIGITS[ch]
            seen = True
        elif ch in CN_SMALL:
            unit = CN_SMALL[ch]
            section += (num if num or seen else 1) * unit
            num = 0
            seen = True
        elif ch in CN_BIG:
            unit = CN_BIG[ch]
            section += num
            total += (section if section else 1) * unit
            section = 0
            num = 0
            seen = True
        else:
            return None
    total += section + num
    if not seen:
        return None
    frac = 0.0
    jiao = re.search(r"([零〇壹贰叁肆伍陆柒捌玖一二三四五六七八九])角", dec_part)
    fen = re.search(r"([零〇壹贰叁肆伍陆柒捌玖一二三四五六七八九])分", dec_part)
    if jiao:
        frac += CN_DIGITS[jiao[1]] * 0.1
    if fen:
        frac += CN_DIGITS[fen[1]] * 0.01
    return round(total + frac, 2)


def _extract_arabic_amounts(text: str):
    vals = []
    for m in re.finditer(r"(?:人民币|[¥￥]|RMB|CNY)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)\s*(万)?\s*元", text):
        try:
            num = float(m[1].replace(",", ""))
            if m[2]:
                num *= 10_000
            vals.append((round(num, 2), m[0].strip()))
        except ValueError:
            pass
    return vals


def scan_version(version: dict):
    """Return deterministic rule alerts for a contract version."""
    findings = []
    for kind, group in (("clause", "clauses"), ("attachment", "attachments")):
        for row in version.get(group, []):
            cid, heading, text = row["id"], row["heading"], row["text"]
            # 1. Unfilled placeholders
            placeholders = PLACEHOLDER_RE.findall(text)
            if placeholders:
                findings.append(dict(
                    level="high", rule="未填占位符", kind=kind, clause=cid, heading=heading,
                    detail=f"包含 {len(placeholders)} 处未敲定占位符（{'、'.join(dict.fromkeys(placeholders))[:80]}），签署前须明确。",
                    quote=placeholders[0],
                ))
            # 2. Vague expressions in operational clauses
            vague_hits = [w for w in VAGUE_TERMS if w in text]
            if vague_hits and re.search(r"付|款|交付|验收|期限|整改|响应|完成|违约|解除|服务", text + heading):
                findings.append(dict(
                    level="medium", rule="模糊履约措辞", kind=kind, clause=cid, heading=heading,
                    detail=f"关键履约条款包含模糊表述「{'、'.join(vague_hits)}」，履约时易产生时限或标准分歧。",
                    quote=vague_hits[0],
                ))
            # 3. 定金 vs 订金 check
            if "订金" in text:
                findings.append(dict(
                    level="medium", rule="「订金」法律性质提示", kind=kind, clause=cid, heading=heading,
                    detail="条款使用「订金」（一般视为预付款，不适用双倍返还罚则），请确认是否意在约定具有担保效力的「定金」。",
                    quote="订金",
                ))
            if "定金" in text:
                findings.append(dict(
                    level="info", rule="「定金」法定上限提示", kind=kind, clause=cid, heading=heading,
                    detail="条款约定「定金」，依《民法典》第五百八十六条不得超过主合同标的额的 20%，请核对比例。",
                    quote="定金",
                ))
            # 4. Arabic vs Chinese uppercase amount mismatch in same sentence
            for sentence in re.findall(r"[^。！？\n]+[。！？]?", text):
                arabic = _extract_arabic_amounts(sentence)
                cn_matches = re.findall(r"([零〇壹贰叁肆伍陆柒捌玖拾佰仟万亿]{2,}[元圆](?:整|正|[零壹贰叁肆伍陆柒捌玖角分]*)?)", sentence)
                if len(arabic) == 1 and len(cn_matches) == 1:
                    cn_val = parse_cn_amount(cn_matches[0])
                    if cn_val is not None and abs(cn_val - arabic[0][0]) > 0.01:
                        findings.append(dict(
                            level="high", rule="金额大小写不一致", kind=kind, clause=cid, heading=heading,
                            detail=f"小写金额「{arabic[0][1]}」({arabic[0][0]:,.2f}) 与大写「{cn_matches[0]}」({cn_val:,.2f}) 不一致，存在重大结算争议风险！",
                            quote=sentence.strip()[:120],
                        ))
            # 5. Date range inversion (自 YYYY年M月D日 至 YYYY年M月D日)
            for m in re.finditer(r"自\s*(20\d{2})年(\d{1,2})月(\d{1,2})日.{0,8}?至\s*(20\d{2})年(\d{1,2})月(\d{1,2})日", text):
                try:
                    d1 = date(int(m[1]), int(m[2]), int(m[3]))
                    d2 = date(int(m[4]), int(m[5]), int(m[6]))
                    if d2 < d1:
                        findings.append(dict(
                            level="high", rule="起止日期倒挂", kind=kind, clause=cid, heading=heading,
                            detail=f"终止日期（{d2.isoformat()}）早于起始日期（{d1.isoformat()}），请核对日期笔误。",
                            quote=m[0],
                        ))
                except ValueError:
                    pass
    return findings
