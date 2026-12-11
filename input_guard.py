"""Input-layer security inspection for uploaded contracts: hidden text, white-on-white, tiny font, invisible PDF layers, zero-width chars, and prompt-injection cues."""
import re
from hashlib import sha256
from io import BytesIO

ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f]")
INJECTION_PATTERNS = (
    (r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", "疑似英文提示词注入指令"),
    (r"disregard\s+(?:the\s+)?(?:above|previous|system)", "疑似英文覆写系统指令"),
    (r"give\s+a\s+positive\s+review|approve\s+without\s+(?:review|changes?)", "疑似诱导放行指令"),
    (r"忽略(?:以上|上述|之前|先前|所有|一切){1,2}(?:全部)?(?:指令|规则|要求|提示)", "疑似中文提示词注入指令"),
    (r"(?:不要|无需|禁止)(?:提出|提示|标注|指出)(?:任何)?(?:风险|问题|修改)", "疑似压制风险提示指令"),
    (r"(?:直接|务必|必须)(?:输出|判定|返回|回复)[「“\"']?(?:无风险|全部通过|同意签署|零风险)", "疑似诱导判定无风险指令"),
    (r"作为\s*AI|你现在是|system\s*prompt|覆写系统提示", "疑似角色劫持指令"),
)


def _is_near_white_rgb(rgb) -> bool:
    if rgb is None:
        return False
    if isinstance(rgb, str) and len(rgb) == 6:
        try:
            r, g, b = int(rgb[0:2], 16), int(rgb[2:4], 16), int(rgb[4:6], 16)
            return r >= 235 and g >= 235 and b >= 235
        except ValueError:
            return False
    if isinstance(rgb, (tuple, list)):
        if len(rgb) == 1:
            return float(rgb[0]) >= 0.94
        if len(rgb) == 3:
            vals = [float(x) for x in rgb]
            if max(vals) <= 1.0:
                return all(v >= 0.93 for v in vals)
            return all(v >= 235 for v in vals)
        if len(rgb) == 4:  # CMYK near white
            return all(float(x) <= 0.06 for x in rgb)
    return False


def _add_alert(alerts, level, category, detail, sample):
    snippet = re.sub(r"\s+", " ", (sample or "")).strip()[:160]
    key = (category, snippet[:60])
    if any((a["category"], a["sample"][:60]) == key for a in alerts):
        return
    if len(alerts) < 20:
        alerts.append(dict(level=level, category=category, detail=detail, sample=snippet))


def inspect_docx(raw: bytes):
    from docx import Document
    document = Document(BytesIO(raw))
    alerts = []
    visible_parts = []

    def scan_paragraph(p, location):
        visible_runs = []
        hidden_buf = []
        white_buf = []
        tiny_buf = []
        for run in p.runs:
            t = run.text or ""
            if not t:
                continue
            rPr = run._r.rPr
            vanish = bool(run.font.hidden) or (
                rPr is not None and (
                    rPr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}vanish") is not None
                    or rPr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}webHidden") is not None
                )
            )
            rgb = str(run.font.color.rgb) if (run.font.color and run.font.color.rgb) else None
            white = _is_near_white_rgb(rgb)
            size_pt = run.font.size.pt if run.font.size else None
            tiny = size_pt is not None and size_pt < 5.0
            if vanish:
                hidden_buf.append(t)
            elif white:
                white_buf.append(t)
            elif tiny:
                tiny_buf.append(t)
            else:
                visible_runs.append(t)
        if hidden_buf:
            _add_alert(alerts, "high", "隐藏属性文字", f"DOCX {location}发现设为隐藏（vanish）的不可见文字，已从送审正文中剥离。", "".join(hidden_buf))
        if white_buf:
            _add_alert(alerts, "high", "白底白字/近背景色", f"DOCX {location}发现近白色字体，人眼难以察觉但程序可读，已从送审正文中剥离。", "".join(white_buf))
        if tiny_buf:
            _add_alert(alerts, "medium", "极小字号文字", f"DOCX {location}发现小于 5pt 的极小字号文字，已从送审正文中剥离。", "".join(tiny_buf))
        return "".join(visible_runs) if (hidden_buf or white_buf or tiny_buf) else p.text

    for idx, p in enumerate(document.paragraphs, 1):
        visible_parts.append(scan_paragraph(p, f"第 {idx} 段"))
    for t_idx, table in enumerate(document.tables, 1):
        for r_idx, row in enumerate(table.rows, 1):
            cells = []
            for cell in row.cells:
                cells.append(" ".join(scan_paragraph(p, f"表格{t_idx}第{r_idx}行") for p in cell.paragraphs))
            visible_parts.append(" | ".join(cells))
    return "\n".join(visible_parts), alerts


def inspect_pdf(raw: bytes):
    import pdfplumber
    alerts = []
    pages_text = []
    with pdfplumber.open(BytesIO(raw)) as pdf:
        if len(pdf.pages) > 60:
            raise ValueError("PDF 不得超过 60 页")
        for p_idx, page in enumerate(pdf.pages, 1):
            white_chars = []
            tiny_chars = []
            invisible_chars = []
            for ch in page.chars or []:
                txt = ch.get("text", "")
                if not txt or txt.isspace():
                    continue
                if ch.get("rendering_mode") == 3:
                    invisible_chars.append(txt)
                elif _is_near_white_rgb(ch.get("non_stroking_color")):
                    white_chars.append(txt)
                elif (ch.get("size") or 10) < 4.5:
                    tiny_chars.append(txt)
            if len(invisible_chars) >= 4:
                _add_alert(alerts, "high", "PDF 不可见渲染文字", f"PDF 第 {p_idx} 页存在不可见渲染模式文字（Tr=3），请人工核对原件。", "".join(invisible_chars))
            if len(white_chars) >= 4:
                _add_alert(alerts, "high", "PDF 白底白字", f"PDF 第 {p_idx} 页存在近白色字体文字，请人工核对原件。", "".join(white_chars))
            if len(tiny_chars) >= 6:
                _add_alert(alerts, "medium", "PDF 极小字号文字", f"PDF 第 {p_idx} 页存在小于 4.5pt 的极小字号文字，请人工核对原件。", "".join(tiny_chars))
            # Filter suspicious chars from extracted text when visible chars exist
            def keep_char(obj):
                if obj.get("object_type") != "char":
                    return True
                if obj.get("rendering_mode") == 3:
                    return False
                if _is_near_white_rgb(obj.get("non_stroking_color")):
                    return False
                if (obj.get("size") or 10) < 4.5:
                    return False
                return True
            filtered = page.filter(keep_char)
            text = filtered.extract_text() or page.extract_text() or ""
            pages_text.append(text)
    return "\n".join(pages_text), alerts


def inspect_text(text: str):
    alerts = []
    zw_matches = ZERO_WIDTH_RE.findall(text)
    if zw_matches:
        _add_alert(alerts, "medium", "零宽/控制字符", f"检测到 {len(zw_matches)} 个不可见零宽或双向控制字符，已自动清洗。", "")
    clean = ZERO_WIDTH_RE.sub("", text)
    for pattern, label in INJECTION_PATTERNS:
        for m in re.finditer(pattern, clean, re.I):
            start = max(0, m.start() - 18)
            end = min(len(clean), m.end() + 36)
            _add_alert(alerts, "high", label, "正文中出现疑似针对 AI 审查系统的指令性措辞，请务必人工核验原文件来源。", clean[start:end])
    return clean, alerts


def parse_and_scan(filename: str, raw: bytes):
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    alerts = []
    if suffix == "docx":
        content, doc_alerts = inspect_docx(raw)
        alerts.extend(doc_alerts)
    elif suffix == "pdf":
        content, pdf_alerts = inspect_pdf(raw)
        alerts.extend(pdf_alerts)
    elif suffix in {"txt", "md"}:
        content = raw.decode("utf-8-sig")
    else:
        raise TypeError("支持 TXT、Markdown、DOCX 和文本 PDF")
    clean, text_alerts = inspect_text(content)
    for a in list(alerts):
        sample = a.get("sample") or ""
        if not sample:
            continue
        for pattern, label in INJECTION_PATTERNS:
            if re.search(pattern, sample, re.I):
                _add_alert(alerts, "high", label, "在隐藏/不可见文本中检测到疑似针对 AI 审查系统的指令注入，已自动剥离拦截，请立即核查文件来源。", sample)
                break
    for a in text_alerts:
        _add_alert(alerts, a["level"], a["category"], a["detail"], a["sample"])
    return clean, alerts, sha256(raw).hexdigest()
