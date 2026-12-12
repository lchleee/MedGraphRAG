"""生成福州大学本科毕业设计（论文）格式的 Word 文档。

输入：docs/paper/body1.md、body2.md、body3.md（Markdown 正文）
输出：工作区根目录下的 docx

排版依据《福州大学本科生毕业设计（论文）撰写规范》：
    A4，上/左 25mm，下/右 20mm
    章标题 黑体小二 居中，段后 30pt；一级节 黑体三号；二级节 黑体小三
    正文 宋体小四，固定行距 20pt，首行缩进 2 字符
    图题、表题 宋体五号；表序表名在表上方，图序图名在图下方；表格不加左右边线
    参考文献 宋体五号，固定行距 17pt，段前 3pt
    篇眉：奇数页论文题目、偶数页“福州大学本科生毕业设计（论文）”，宋体五号居中加横线
    页码：正文起阿拉伯数字，页脚居中

用法：backend/.venv/Scripts/python.exe docs/paper/build_paper.py
"""

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
PAPER_DIR = Path(__file__).resolve().parent
OUT = ROOT.parent / "医学知识图谱增强的问答与风险评估系统.docx"

TITLE = "医学知识图谱增强的问答与风险评估系统"
SUBTITLE = "——基于 MedGraphRAG 的设计与实现"

CN_ABSTRACT = (
    "针对通用大语言模型在医学问答中难以给出可核查依据、且容易越出知识边界的问题，本文设计并实现了一个知识图谱增强的"
    "医学问答与健康风险评估系统。系统以 233 个实体、404 条关系的中文医学知识图谱和 160 条文本片段为共同知识底座，"
    "在同一套别名映射与实体匹配服务之上同时支撑两类任务：医学知识问答与症状风险评估。问答部分提供大模型直答、"
    "普通检索增强生成与图增强检索三种可对比方式；评估部分以结构化问卷采集作答，由确定性规则引擎完成计分、分级与"
    "红旗判定，模型只负责症状抽取与报告措辞，并设计了模型不可用时的降级路径。为提高可溯源性，系统为图谱事实与"
    "文本证据统一分配编号，要求模型逐句标注引用、由系统核对编号的真实性，并对未标注的句子按字面重合度标注支持程度。"
    "在 50 道题的测试集上，图增强检索的回答准确率为 98.9%，显著高于普通检索增强生成的 73.3%（McNemar 检验 p=0.0005）；"
    "同批次消融实验表明图谱结构化事实贡献了 23.3 个百分点，而意图过滤对准确率没有实质影响；引入图谱事实编号后，45 道题的"
    "142 条自报引用编号全部有效，73.5% 的句子可追溯到具体证据。需要说明的是，"
    "测试集与知识库同源、评价由作者依据定稿规则完成，结论适用于本实验设定，不宜外推为临床性能。"
    "本文的贡献在于：问答与评估共享知识底座的架构、确定性规则与生成式模型的职责分离，"
    "以及可逐句核对且经验证有效的证据可追溯机制。"
)

CN_KEYWORDS = "医学知识图谱；检索增强生成；证据可追溯；健康风险评估；大语言模型"

EN_TITLE = "A Knowledge-Graph-Enhanced System for Medical Question Answering and Health Risk Assessment"
EN_ABSTRACT = (
    "General-purpose large language models often fail to provide verifiable evidence in medical question answering and "
    "tend to exceed the boundary of their knowledge. This paper designs and implements a knowledge-graph-enhanced system "
    "for medical question answering and health risk assessment. Built on a Chinese medical knowledge graph of 233 entities "
    "and 404 relations together with 160 text chunks, the system shares a single alias dictionary and entity-matching "
    "service across two tasks: knowledge question answering and symptom-based risk assessment. The answering module offers "
    "three comparable modes: direct LLM answering, ordinary retrieval-augmented generation (RAG), and graph-enhanced "
    "retrieval (GraphRAG). The assessment module collects answers through structured questionnaires, and a deterministic "
    "rule engine performs scoring, grading and red-flag detection, while the model is restricted to symptom extraction and "
    "report wording, with a degraded path when the model is unavailable. To improve traceability, graph facts and text "
    "evidence are assigned unified identifiers; the model is required to cite them sentence by sentence, and the system "
    "verifies that every cited identifier exists. Uncited sentences are labelled by lexical overlap into four levels. "
    "On a 50-question test set, GraphRAG achieves an accuracy of 98.9%, significantly higher than RAG at 73.3% "
    "(McNemar test, p=0.0005). An ablation study shows that graph facts contribute 24.4 percentage points, whereas intent "
    "filtering has no effect on accuracy. After introducing graph-fact identifiers, all 142 self-reported citations across "
    "45 questions are valid, and 73.5% of sentences can be traced to specific evidence. The system is covered by 130 "
    "automated tests. Because the test set is drawn from the same knowledge base and scoring was performed by the author "
    "against pre-registered rules, the results characterise this experimental setting rather than clinical performance. "
    "The main contributions are a shared knowledge base for two tasks, a separation of duties between deterministic rules "
    "and the generative model, and a verifiable sentence-level evidence traceability mechanism."
)

EN_KEYWORDS = "medical knowledge graph; retrieval-augmented generation; evidence traceability; health risk assessment; large language model"

SONG = "宋体"
HEI = "黑体"
TNR = "Times New Roman"
ARIAL_BLACK = "Arial Black"


# --------------------------------------------------------------------- 基础工具
def set_run_font(run, name: str, size: float, bold: bool = False, color: RGBColor | None = None):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)
    rfonts.set(qn("w:eastAsia"), name)


def fmt_para(p, line_pt: float | None = 20, before: float = 0, after: float = 0,
             align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent_chars: float = 0, size_pt: float = 12):
    pf = p.paragraph_format
    if line_pt:
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        pf.line_spacing = Pt(line_pt)
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.alignment = align
    if indent_chars:
        pf.first_line_indent = Pt(size_pt * indent_chars)
    return p


def add_field(paragraph, instr: str, placeholder: str = ""):
    """插入 Word 域（如 TOC、PAGE）。"""
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr_el = OxmlElement("w:instrText")
    instr_el.set(qn("xml:space"), "preserve")
    instr_el.text = instr
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    text_el = OxmlElement("w:t")
    text_el.text = placeholder
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr_el)
    run._r.append(fld_sep)
    run._r.append(text_el)
    run._r.append(fld_end)
    return run


def add_bottom_border(paragraph):
    p_pr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "000000")
    borders.append(bottom)
    p_pr.append(borders)


def enable_even_odd_headers(doc):
    settings = doc.settings.element
    if settings.find(qn("w:evenAndOddHeaders")) is None:
        el = OxmlElement("w:evenAndOddHeaders")
        settings.append(el)


def restart_page_numbering(section, start: int = 1):
    sect_pr = section._sectPr
    pg = sect_pr.find(qn("w:pgNumType"))
    if pg is None:
        pg = OxmlElement("w:pgNumType")
        sect_pr.append(pg)
    pg.set(qn("w:start"), str(start))


def set_cell_text(cell, text: str, bold: bool = False, size: float = 10.5,
                  align=WD_ALIGN_PARAGRAPH.CENTER):
    cell.text = ""
    p = cell.paragraphs[0]
    fmt_para(p, line_pt=14, align=align, size_pt=size)
    run = p.add_run(text)
    set_run_font(run, SONG, size, bold=bold)


def set_table_borders(table):
    """三线表：上下粗线、表头下细线，无左右边线、无竖线。"""
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge, sz in (("top", "12"), ("bottom", "12"), ("insideH", "6")):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), sz)
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    for edge in ("left", "right", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "none")
        el.set(qn("w:sz"), "0")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "auto")
        borders.append(el)
    tbl_pr.append(borders)


# --------------------------------------------------------------------- 封面与前置
def build_cover(doc):
    for _ in range(3):
        p = doc.add_paragraph()
        fmt_para(p, line_pt=20, align=WD_ALIGN_PARAGRAPH.CENTER)

    p = doc.add_paragraph()
    fmt_para(p, line_pt=30, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(p.add_run("福州大学"), HEI, 26, bold=True)

    p = doc.add_paragraph()
    fmt_para(p, line_pt=30, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(p.add_run("本科毕业设计（论文）"), HEI, 22, bold=True)

    for _ in range(3):
        p = doc.add_paragraph()
        fmt_para(p, line_pt=20, align=WD_ALIGN_PARAGRAPH.CENTER)

    p = doc.add_paragraph()
    fmt_para(p, line_pt=30, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(p.add_run(TITLE), HEI, 16, bold=True)

    p = doc.add_paragraph()
    fmt_para(p, line_pt=28, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(p.add_run(SUBTITLE), HEI, 14)

    for _ in range(3):
        p = doc.add_paragraph()
        fmt_para(p, line_pt=20, align=WD_ALIGN_PARAGRAPH.CENTER)

    rows = [
        ("学    院", "＿＿＿＿＿＿＿＿＿＿"),
        ("专    业", "＿＿＿＿＿＿＿＿＿＿"),
        ("年    级", "＿＿＿＿＿＿＿＿＿＿"),
        ("学    号", "＿＿＿＿＿＿＿＿＿＿"),
        ("姓    名", "林彩华"),
        ("指导教师", "＿＿＿＿＿＿＿＿＿＿"),
    ]
    for label, value in rows:
        p = doc.add_paragraph()
        fmt_para(p, line_pt=28, align=WD_ALIGN_PARAGRAPH.CENTER)
        set_run_font(p.add_run(f"{label}：{value}"), SONG, 14)

    for _ in range(2):
        p = doc.add_paragraph()
        fmt_para(p, line_pt=20, align=WD_ALIGN_PARAGRAPH.CENTER)
    p = doc.add_paragraph()
    fmt_para(p, line_pt=28, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(p.add_run("2026 年 12 月"), SONG, 14)


def build_cn_abstract(doc):
    p = doc.add_paragraph()
    fmt_para(p, line_pt=30, before=6, after=6, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(p.add_run(TITLE), HEI, 18, bold=True)

    p = doc.add_paragraph()
    fmt_para(p, line_pt=24, before=6, after=6, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(p.add_run("摘  要"), HEI, 14, bold=True)

    p = doc.add_paragraph()
    fmt_para(p, line_pt=20, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent_chars=2)
    set_run_font(p.add_run(CN_ABSTRACT), SONG, 12)

    p = doc.add_paragraph()
    fmt_para(p, line_pt=16, before=12, align=WD_ALIGN_PARAGRAPH.LEFT)
    set_run_font(p.add_run("关键词："), HEI, 12, bold=True)
    set_run_font(p.add_run(CN_KEYWORDS), HEI, 12)


def build_en_abstract(doc):
    p = doc.add_paragraph()
    fmt_para(p, line_pt=24, before=6, after=6, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(p.add_run(EN_TITLE), ARIAL_BLACK, 15, bold=True)

    p = doc.add_paragraph()
    fmt_para(p, line_pt=24, before=6, after=6, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(p.add_run("Abstract"), ARIAL_BLACK, 14, bold=True)

    p = doc.add_paragraph()
    fmt_para(p, line_pt=16, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent_chars=2, size_pt=12)
    set_run_font(p.add_run(EN_ABSTRACT), TNR, 12)

    p = doc.add_paragraph()
    fmt_para(p, line_pt=16, before=12, align=WD_ALIGN_PARAGRAPH.LEFT)
    set_run_font(p.add_run("Key words: "), ARIAL_BLACK, 12, bold=True)
    set_run_font(p.add_run(EN_KEYWORDS), ARIAL_BLACK, 12)


def build_toc(doc):
    p = doc.add_paragraph()
    fmt_para(p, line_pt=24, before=6, after=18, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(p.add_run("目  录"), HEI, 16, bold=True)

    for _ in range(1):
        p = doc.add_paragraph()
        fmt_para(p, line_pt=20)

    p = doc.add_paragraph()
    fmt_para(p, line_pt=20, align=WD_ALIGN_PARAGRAPH.LEFT)
    run = add_field(p, 'TOC \\o "1-3" \\h \\z \\u', "（打开 Word 后按 Ctrl+A、再按 F9 生成目录）")
    set_run_font(run, SONG, 10.5, color=RGBColor(0x80, 0x80, 0x80))


# --------------------------------------------------------------------- 正文解析
def read_body() -> str:
    parts = []
    for name in ("body1.md", "body2.md", "body3.md"):
        parts.append((PAPER_DIR / name).read_text(encoding="utf-8"))
    return "\n".join(parts)


def add_body_paragraph(doc, text: str):
    text = text.replace("`", "")
    p = doc.add_paragraph()
    fmt_para(p, line_pt=20, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent_chars=2)
    # 表下注文用五号字，与表题同字号
    if text.startswith("注："):
        fmt_para(p, line_pt=16, before=2, after=6, align=WD_ALIGN_PARAGRAPH.LEFT)
        p.paragraph_format.first_line_indent = Pt(0)
        set_run_font(p.add_run(text), SONG, 10.5)
        return
    # 参考文献序号按规范置于右上角（上标）
    for part in re.split(r"(\[\d+(?:[-,，]\d+)*\])", text):
        if not part:
            continue
        run = p.add_run(part)
        set_run_font(run, SONG, 12)
        if re.fullmatch(r"\[\d+(?:[-,，]\d+)*\]", part):
            run.font.superscript = True


def add_chapter_heading(doc, text: str, first: bool = False):
    p = doc.add_paragraph()
    fmt_para(p, line_pt=20, before=0, after=30, align=WD_ALIGN_PARAGRAPH.CENTER)
    if not first:
        p.paragraph_format.page_break_before = True
    set_run_font(p.add_run(text), HEI, 18, bold=True)
    # 让标题进入目录：使用大纲级别 1
    p_pr = p._p.get_or_add_pPr()
    outline = OxmlElement("w:outlineLvl")
    outline.set(qn("w:val"), "0")
    p_pr.append(outline)


def add_section_heading(doc, text: str, level: int):
    p = doc.add_paragraph()
    if level == 1:
        fmt_para(p, line_pt=20, before=6, after=18, align=WD_ALIGN_PARAGRAPH.LEFT)
        set_run_font(p.add_run(text), HEI, 16, bold=True)
        outline_val = "1"
    else:
        fmt_para(p, line_pt=20, before=3, after=12, align=WD_ALIGN_PARAGRAPH.LEFT, indent_chars=2)
        set_run_font(p.add_run(text), HEI, 15, bold=True)
        outline_val = "2"
    p_pr = p._p.get_or_add_pPr()
    outline = OxmlElement("w:outlineLvl")
    outline.set(qn("w:val"), outline_val)
    p_pr.append(outline)


def add_figure(doc, caption: str, image_path: Path):
    # 图片段落不能用固定行距，否则行高会把内嵌图片裁掉
    from PIL import Image

    with Image.open(image_path) as im:
        ratio = im.height / im.width
    width_cm = 12.8 if ratio > 0.78 else 14.2

    p = doc.add_paragraph()
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    p.paragraph_format.keep_with_next = True
    run = p.add_run()
    run.add_picture(str(image_path), width=Cm(width_cm))

    cap = doc.add_paragraph()
    fmt_para(cap, line_pt=16, before=3, after=8, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(cap.add_run(caption), SONG, 10.5)


def add_table(doc, caption: str, rows: list[list[str]]):
    cap = doc.add_paragraph()
    fmt_para(cap, line_pt=16, before=6, after=3, align=WD_ALIGN_PARAGRAPH.CENTER)
    cap.paragraph_format.keep_with_next = True
    set_run_font(cap.add_run(caption), SONG, 10.5)

    n_cols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=n_cols)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)

    # 按各列文本的显示宽度分配列宽（中文字符按 2 个宽度计），正文可用宽度约 16.5cm
    usable = 16.5

    def display_width(text: str) -> int:
        return sum(2 if ord(ch) > 127 else 1 for ch in text)

    weights = []
    for j in range(n_cols):
        longest = max(display_width(r[j]) if j < len(r) else 0 for r in rows)
        # 下限保证短列（如“优先级”）不被挤压，上限避免长文本列独占宽度
        weights.append(max(10, min(longest, 34)))
    total_weight = sum(weights)
    for j, weight in enumerate(weights):
        col_width = Cm(usable * weight / total_weight)
        table.columns[j].width = col_width
        for row in table.rows:
            row.cells[j].width = col_width

    for i, row in enumerate(rows):
        for j in range(n_cols):
            text = row[j] if j < len(row) else ""
            align = WD_ALIGN_PARAGRAPH.CENTER if (i == 0 or j > 0) else WD_ALIGN_PARAGRAPH.LEFT
            set_cell_text(table.cell(i, j), text, bold=(i == 0), align=align)

    # 表格尽量不跨页：行不拆分，除最后一行外与下一行保持同页
    for i, row in enumerate(table.rows):
        tr_pr = row._tr.get_or_add_trPr()
        cant_split = OxmlElement("w:cantSplit")
        tr_pr.append(cant_split)
        if i < len(rows) - 1:
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.keep_with_next = True

    spacer = doc.add_paragraph()
    fmt_para(spacer, line_pt=12, after=0)
    for run in spacer.runs:
        set_run_font(run, SONG, 10.5)


def add_reference(doc, text: str):
    p = doc.add_paragraph()
    fmt_para(p, line_pt=17, before=3, after=0, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    set_run_font(p.add_run(text), SONG, 10.5)


# --------------------------------------------------------------------- 解析主循环
def parse_body(doc, markdown: str):
    lines = markdown.splitlines()
    i = 0
    chapter_index = 0
    in_references = False

    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 章标题
        if stripped.startswith("# "):
            text = stripped[2:].strip()
            if text == "参考文献":
                in_references = True
            chapter_index += 1
            add_chapter_heading(doc, text, first=(chapter_index == 1))
            i += 1
            continue

        # 节标题
        if stripped.startswith("## "):
            add_section_heading(doc, stripped[3:].strip(), 1)
            i += 1
            continue
        if stripped.startswith("### "):
            add_section_heading(doc, stripped[4:].strip(), 2)
            i += 1
            continue

        # 图
        m = re.match(r"^!\[(.+?)\]\((.+?)\)$", stripped)
        if m:
            caption, rel = m.group(1), m.group(2)
            add_figure(doc, caption, PAPER_DIR.parent / rel)
            i += 1
            continue

        # 表题（\[表x-y ...\]）
        m = re.match(r"^\\\[(.+?)\\\]$", stripped)
        if m:
            caption = m.group(1)
            i += 1
            # 跳过空行，收集表格
            while i < len(lines) and not lines[i].strip():
                i += 1
            table_rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw = lines[i].strip().strip("|")
                cells = [c.strip() for c in raw.split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    table_rows.append(cells)
                i += 1
            if table_rows:
                add_table(doc, caption, table_rows)
            continue

        # 参考文献条目
        if in_references and re.match(r"^\[\d+\]", stripped):
            add_reference(doc, stripped)
            i += 1
            continue

        add_body_paragraph(doc, stripped)
        i += 1


# --------------------------------------------------------------------- 篇眉页码
def setup_headers_and_footers(doc):
    enable_even_odd_headers(doc)

    # 前置部分：不显示页码
    front = doc.sections[0]
    front.footer.is_linked_to_previous = False
    front.header.is_linked_to_previous = False

    body = doc.sections[-1]
    restart_page_numbering(body, 1)
    body.header.is_linked_to_previous = False
    body.even_page_header.is_linked_to_previous = False
    body.footer.is_linked_to_previous = False

    # 奇数页篇眉：论文题目
    odd = body.header.paragraphs[0]
    odd.text = ""
    fmt_para(odd, line_pt=15, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(odd.add_run(TITLE), SONG, 10.5)
    add_bottom_border(odd)

    # 偶数页篇眉
    even = body.even_page_header.paragraphs[0]
    even.text = ""
    fmt_para(even, line_pt=15, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_run_font(even.add_run("福州大学本科生毕业设计（论文）"), SONG, 10.5)
    add_bottom_border(even)

    # 页脚页码
    footer = body.footer.paragraphs[0]
    footer.text = ""
    fmt_para(footer, line_pt=15, align=WD_ALIGN_PARAGRAPH.CENTER)
    run = add_field(footer, "PAGE", "1")
    set_run_font(run, SONG, 10.5)


def count_chinese(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fa5]", text))


def main():
    doc = Document()

    # 页面设置
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.0)

    # 默认样式（避免 Word 默认字体干扰）
    style = doc.styles["Normal"]
    style.font.name = SONG
    style.font.size = Pt(12)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), SONG)

    build_cover(doc)

    # 新节：摘要
    for builder in (build_cn_abstract, build_en_abstract, build_toc):
        doc.add_section(WD_SECTION.NEW_PAGE)
        builder(doc)

    # 新节：正文
    doc.add_section(WD_SECTION.NEW_PAGE)
    body_md = read_body()
    parse_body(doc, body_md)

    setup_headers_and_footers(doc)
    doc.save(OUT)

    total = count_chinese(body_md)
    print(f"[完成] {OUT}")
    print(f"        正文中文字符数（含标题与参考文献，粗略统计）：{total}")
    print(f"        段落数：{len(doc.paragraphs)}，表格数：{len(doc.tables)}")


if __name__ == "__main__":
    main()
