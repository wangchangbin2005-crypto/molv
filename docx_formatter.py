"""Formal Chinese Legal Contract Word (.docx) Formatter.

Generates law-firm / enterprise-grade A4 Chinese contracts with:
- Standard A4 page & margins (2.54cm top/bottom, 2.8cm left/right)
- Proper Chinese typography (SimHei for title & clause headings, SimSun + Times New Roman for body)
- Formal Chinese article numbering (第一条、第二条...)
- First-line 2-character indentation, 24pt fixed line spacing, justified alignment
- Clean header (from page 2) & automatic PAGE / NUMPAGES footer (第 X 页  共 Y 页)
- Subtle yellow highlight on remaining 【待确认】/【待核实】 placeholders
- Non-splitting dual-column formal signature & seal block
"""

from __future__ import annotations

import re
from io import BytesIO
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX, WD_LINE_SPACING
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

_CN_DIGITS = "零一二三四五六七八九"
_PLACEHOLDER_RE = re.compile(r"(【[^】]*(?:待确认|待核实|待填写|待补充|业务确认)[^】]*】)")
_PARTY_PREFIX_RE = re.compile(r"^((?:甲方|乙方|丙方)(?:（[^）]*）|\([^)]*\))?[：:])(.*)$")


def _to_cn_num(num_str: str) -> str:
    """Convert positive integer string (1..99) to formal Chinese numeral."""
    if not num_str.isdigit():
        return num_str
    n = int(num_str)
    if n <= 0 or n >= 100:
        return num_str
    if n < 10:
        return _CN_DIGITS[n]
    tens, ones = divmod(n, 10)
    if tens == 1:
        return "十" if ones == 0 else f"十{_CN_DIGITS[ones]}"
    return f"{_CN_DIGITS[tens]}十" if ones == 0 else f"{_CN_DIGITS[tens]}十{_CN_DIGITS[ones]}"


def _set_run_font(
    run,
    *,
    east_asia: str = "宋体",
    ascii_font: str = "Times New Roman",
    size_pt: float = 12,
    bold: bool = False,
    color: RGBColor = RGBColor(0x11, 0x11, 0x11),
):
    run.bold = bold
    run.font.name = ascii_font
    run.font.size = Pt(size_pt)
    run.font.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), ascii_font)
    rFonts.set(qn("w:hAnsi"), ascii_font)
    rFonts.set(qn("w:cs"), ascii_font)
    rFonts.set(qn("w:eastAsia"), east_asia)


def _add_field(paragraph, field_name: str, *, size_pt: float = 9.5, color: RGBColor = RGBColor(0x55, 0x55, 0x55)):
    run_begin = paragraph.add_run()
    _set_run_font(run_begin, east_asia="宋体", size_pt=size_pt, color=color)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    run_begin._r.append(fld_begin)

    run_instr = paragraph.add_run()
    _set_run_font(run_instr, east_asia="宋体", size_pt=size_pt, color=color)
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_name} "
    run_instr._r.append(instr)

    run_sep = paragraph.add_run()
    _set_run_font(run_sep, east_asia="宋体", size_pt=size_pt, color=color)
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    run_sep._r.append(fld_sep)

    run_end = paragraph.add_run()
    _set_run_font(run_end, east_asia="宋体", size_pt=size_pt, color=color)
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run_end._r.append(fld_end)


def _add_bottom_border(paragraph, color_hex: str = "BFBFBF", sz: str = "4"):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:bottom w:val="single" w:sz="{sz}" w:space="4" w:color="{color_hex}"/>'
        f"</w:pBdr>"
    )
    pPr.append(pBdr)


def _set_table_no_borders(table):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '  <w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '  <w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def _prevent_row_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def _add_body_paragraph(doc: Document, text: str, *, indent: bool = True):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(24)
    pf.space_before = Pt(0)
    pf.space_after = Pt(3)
    if indent:
        pf.first_line_indent = Pt(24)

    m = _PARTY_PREFIX_RE.match(text)
    if m:
        prefix, rest = m.group(1), m.group(2)
        r_pre = p.add_run(prefix)
        _set_run_font(r_pre, east_asia="宋体", size_pt=12, bold=True)
        text = rest

    parts = _PLACEHOLDER_RE.split(text)
    for part in parts:
        if not part:
            continue
        r = p.add_run(part)
        if _PLACEHOLDER_RE.fullmatch(part):
            _set_run_font(r, east_asia="宋体", size_pt=12, bold=True, color=RGBColor(0x8A, 0x4B, 0x08))
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        else:
            _set_run_font(r, east_asia="宋体", size_pt=12, bold=False)
    return p


def _add_clause_heading(doc: Document, clause_id: str, heading: str):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(24)
    pf.first_line_indent = Pt(24)
    pf.space_before = Pt(10)
    pf.space_after = Pt(3)
    pf.keep_with_next = True

    clean_heading = heading.strip()
    if str(clause_id) == "0":
        label = clean_heading
    else:
        cn_num = _to_cn_num(str(clause_id).strip())
        label = f"第{cn_num}条  {clean_heading}" if clean_heading else f"第{cn_num}条"

    r = p.add_run(label)
    _set_run_font(r, east_asia="黑体", size_pt=12, bold=True, color=RGBColor(0x00, 0x00, 0x00))
    return p


def _configure_footer(footer):
    p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    gray = RGBColor(0x55, 0x55, 0x55)

    r1 = p.add_run("第 ")
    _set_run_font(r1, east_asia="宋体", size_pt=9.5, color=gray)
    _add_field(p, "PAGE", size_pt=9.5, color=gray)
    r2 = p.add_run(" 页  共 ")
    _set_run_font(r2, east_asia="宋体", size_pt=9.5, color=gray)
    _add_field(p, "NUMPAGES", size_pt=9.5, color=gray)
    r3 = p.add_run(" 页")
    _set_run_font(r3, east_asia="宋体", size_pt=9.5, color=gray)


def build_formal_contract_docx(contract: dict[str, Any], target_version: dict[str, Any]) -> bytes:
    """Build a formal Chinese enterprise legal contract .docx and return raw bytes."""
    doc = Document()

    # 1. Standard A4 Page Setup & Margins
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(2.8)
    section.right_margin = Cm(2.8)
    section.header_distance = Cm(1.5)
    section.footer_distance = Cm(1.5)
    section.different_first_page_header_footer = True

    # Base Normal style defaults
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.font.color.rgb = RGBColor(0x11, 0x11, 0x11)
    rPr = normal.element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:eastAsia"), "宋体")

    title = (contract.get("title") or "合同文本").strip()
    contract_id = (contract.get("id") or "").strip()

    # 2. Running Header (Pages 2+) & Automatic Page Number Footer (All Pages)
    hdr = section.header
    hp = hdr.paragraphs[0] if hdr.paragraphs else hdr.add_paragraph()
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hp.paragraph_format.space_after = Pt(2)
    h_text = f"《{title}》" + (f"    合同编号：{contract_id}" if contract_id else "")
    hr = hp.add_run(h_text)
    _set_run_font(hr, east_asia="宋体", size_pt=9, color=RGBColor(0x66, 0x66, 0x66))
    _add_bottom_border(hp, color_hex="CCCCCC", sz="4")

    _configure_footer(section.first_page_footer)
    _configure_footer(section.footer)

    # 3. Top-Right Contract Number
    if contract_id:
        p_no = doc.add_paragraph()
        p_no.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_no.paragraph_format.space_before = Pt(0)
        p_no.paragraph_format.space_after = Pt(8)
        r_no = p_no.add_run(f"合同编号：{contract_id}")
        _set_run_font(r_no, east_asia="仿宋", size_pt=10.5, color=RGBColor(0x33, 0x33, 0x33))

    # 4. Formal Centered Black Title (22pt 二号黑体加粗)
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(6)
    p_title.paragraph_format.space_after = Pt(18)
    p_title.paragraph_format.line_spacing = Pt(30)
    r_title = p_title.add_run(title)
    _set_run_font(r_title, east_asia="黑体", size_pt=22, bold=True, color=RGBColor(0x00, 0x00, 0x00))

    # 5. Structured Clauses
    clauses = target_version.get("clauses") or []
    full_text_parts: list[str] = []
    for clause in clauses:
        cid = str(clause.get("id", ""))
        heading = str(clause.get("heading", ""))
        text = str(clause.get("text", ""))
        full_text_parts.append(text)
        if heading or cid != "0":
            _add_clause_heading(doc, cid, heading)
        for line in text.splitlines():
            clean_line = line.strip()
            if clean_line:
                _add_body_paragraph(doc, clean_line, indent=True)

    # 6. Formal Dual-Column Signature & Seal Block (if not already present in text)
    joined_text = "\n".join(full_text_parts)
    if "甲方（盖章）" not in joined_text and "法定代表人或授权代表" not in joined_text:
        p_end = doc.add_paragraph()
        p_end.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_end.paragraph_format.space_before = Pt(16)
        p_end.paragraph_format.space_after = Pt(14)
        p_end.paragraph_format.keep_with_next = True
        r_end = p_end.add_run(f"（以下无正文，为《{title}》签署页）")
        _set_run_font(r_end, east_asia="宋体", size_pt=11, color=RGBColor(0x33, 0x33, 0x33))

        tbl = doc.add_table(rows=4, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_no_borders(tbl)

        sig_rows = [
            ("甲方（盖章）：", "乙方（签字/盖章）："),
            ("法定代表人或授权代表（签字）：", "法定代表人或授权代表（签字）："),
            ("联系地址：", "联系地址："),
            ("签订日期：      年    月    日", "签订日期：      年    月    日"),
        ]
        for row_idx, (left_lbl, right_lbl) in enumerate(sig_rows):
            row = tbl.rows[row_idx]
            _prevent_row_split(row)
            for col_idx, lbl in enumerate((left_lbl, right_lbl)):
                cell = row.cells[col_idx]
                cell.width = Cm(7.7)
                cp = cell.paragraphs[0]
                cp.paragraph_format.space_before = Pt(6)
                cp.paragraph_format.space_after = Pt(10)
                cp.paragraph_format.line_spacing = Pt(22)
                cr = cp.add_run(lbl)
                _set_run_font(cr, east_asia="宋体", size_pt=11.5, bold=(row_idx == 0))

    # 7. Formal Attachments (Each on a New Page)
    attachments = target_version.get("attachments") or []
    for att in attachments:
        doc.add_page_break()
        att_id = str(att.get("id", "")).strip()
        att_heading = str(att.get("heading", "")).strip()
        p_att = doc.add_paragraph()
        p_att.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_att.paragraph_format.space_before = Pt(6)
        p_att.paragraph_format.space_after = Pt(14)
        p_att.paragraph_format.keep_with_next = True
        att_title = f"附件 {att_id}：{att_heading}" if att_id else (att_heading or "合同附件")
        r_att = p_att.add_run(att_title)
        _set_run_font(r_att, east_asia="黑体", size_pt=16, bold=True, color=RGBColor(0x00, 0x00, 0x00))

        for line in str(att.get("text", "")).splitlines():
            clean_line = line.strip()
            if clean_line:
                _add_body_paragraph(doc, clean_line, indent=True)

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
