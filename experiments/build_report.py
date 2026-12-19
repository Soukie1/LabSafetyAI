"""Build the course paper from the official cover template and measured results.

The script reads the original template in the course folder (never modifying it) and writes a
new DOCX under ``report/``. Personal fields (major/name/student ID) are intentionally left as
fill-in placeholders because they were not provided.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "docs" / "figures"
RESULTS = ROOT / "experiments" / "results"
REPORT_DIR = ROOT / "report"
REPORT_DIR.mkdir(exist_ok=True)
TEMPLATE = Path(r"E:\lsq24\作业\人工智能\课程论文\2 期末课程论文模版.docx")
OUT_DOCX = REPORT_DIR / "学号_姓名_基于知识图谱与检索增强生成的高校实验室安全智能问答系统.docx"

SUMMARY = json.loads((RESULTS / "summary.json").read_text(encoding="utf-8"))
QA = json.loads((RESULTS / "qa_metrics.json").read_text(encoding="utf-8"))

INK = "1A2D2A"
TEAL = "0F6F65"
GRAY = "5C716C"
LIGHT = "EEF7F3"
HEADER_FILL = "155E56"


# --------------------------------------------------------------------------- low-level helpers
def set_run_font(run, size=10.5, bold=False, color=None, east="宋体", latin="Times New Roman", italic=False):
    run.font.name = latin
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), latin)
    rfonts.set(qn("w:hAnsi"), latin)
    rfonts.set(qn("w:eastAsia"), east)
    return run


def clear_runs(paragraph):
    for run in list(paragraph.runs):
        run._element.getparent().remove(run._element)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)
    shd.set(qn("w:val"), "clear")


def set_cell_margins(cell, top=60, start=85, bottom=55, end=85):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_table_borders(table, color="C9DBD4", size="4"):
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), size)
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), color)


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def add_page_number_footer(section):
    section.different_first_page_header_footer = True
    # Clear first-page footer.
    first = section.first_page_footer
    if first.paragraphs:
        clear_runs(first.paragraphs[0])
        first.paragraphs[0].text = ""
    footer = section.footer
    p = footer.paragraphs[0]
    clear_runs(p)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("— ")
    set_run_font(run, 9, color="788D87")
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run2 = p.add_run()
    set_run_font(run2, 9, color="788D87")
    run2._r.append(fld_begin)
    run2._r.append(instr)
    run2._r.append(fld_end)
    run3 = p.add_run(" —")
    set_run_font(run3, 9, color="788D87")


# --------------------------------------------------------------------------- cover
def build_cover(doc: Document) -> None:
    paras = doc.paragraphs
    title1, title2 = "基于知识图谱与检索增强生成的", "高校实验室安全智能问答系统"
    paras[3].runs[0].text = title1
    for r in list(paras[3].runs)[1:]:
        r._element.getparent().remove(r._element)
    paras[4].runs[0].text = title2
    for r in list(paras[4].runs)[1:]:
        r._element.getparent().remove(r._element)

    def fill_underlined(index, value):
        p = paras[index]
        # First four runs hold the label; underlined runs after them hold the blank field.
        labelled = p.runs[:4]
        under = [r for r in p.runs if r.font.underline]
        if not under:
            return
        under[0].text = value
        for r in under[1:]:
            r._element.getparent().remove(r._element)

    fill_underlined(9, "（请填写）")
    fill_underlined(10, "（请填写）")
    fill_underlined(11, "（请填写）")
    fill_underlined(13, "暂未上传（完整源代码随报告本地提交）")
    fill_underlined(14, "无（课程论文，不投稿）")
    p_date = paras[15]
    clear_runs(p_date)
    run = p_date.add_run("提交日期：  2026  年  12  月  19  日")
    set_run_font(run, 15, bold=True, east="宋体")

    body = doc.element.body
    keep = {p._p for p in paras[:17]}
    for child in list(body):
        if child.tag == qn("w:sectPr"):
            continue
        if child not in keep:
            body.remove(child)
    # The cover fills the first page naturally (as in the official template); no manual
    # page break is needed because it would create a blank second page in Word/LibreOffice.
    section = doc.sections[0]
    add_page_number_footer(section)


# --------------------------------------------------------------------------- report builder
class Builder:
    def __init__(self, doc: Document):
        self.doc = doc
        self.figure_no = 0
        self.table_no = 0
        self.equation_no = 0

    def body(self, text: str, *, indent=True, size=10.5, lead=None, align=WD_ALIGN_PARAGRAPH.JUSTIFY, after=3, line=1.48):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.alignment = align
        pf.first_line_indent = Pt(size * 2) if indent else None
        pf.line_spacing = line
        pf.space_before = Pt(0)
        pf.space_after = Pt(after)
        if lead:
            r = p.add_run(lead)
            set_run_font(r, size, bold=True, color=INK)
        r = p.add_run(text)
        set_run_font(r, size, color=INK)
        return p

    def h1(self, text: str):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf.space_before = Pt(14)
        pf.space_after = Pt(6)
        pf.keep_with_next = True
        pf.line_spacing = 1.2
        r = p.add_run(text)
        set_run_font(r, 14.5, bold=True, color=INK, east="黑体", latin="Times New Roman")
        return p

    def h2(self, text: str):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(9)
        pf.space_after = Pt(4)
        pf.keep_with_next = True
        pf.line_spacing = 1.25
        r = p.add_run(text)
        set_run_font(r, 11.5, bold=True, color=TEAL, east="黑体", latin="Times New Roman")
        return p

    def figure(self, path: Path, caption: str, width_cm=14.3):
        self.figure_no += 1
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(str(path), width=Cm(width_cm))
        c = self.doc.add_paragraph()
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.paragraph_format.space_after = Pt(8)
        c.paragraph_format.line_spacing = 1.15
        r = c.add_run(f"图 {self.figure_no}  {caption}")
        set_run_font(r, 9.2, bold=True, color="405C56")

    def table(self, headers, rows, caption, widths, *, font_size=9.1, align_center_from=1, note=None, header_fill=HEADER_FILL):
        self.table_no += 1
        cap = self.doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.space_before = Pt(7)
        cap.paragraph_format.space_after = Pt(3)
        cap.paragraph_format.keep_with_next = True
        r = cap.add_run(f"表 {self.table_no}  {caption}")
        set_run_font(r, 9.3, bold=True, color="36564F")
        table = self.doc.add_table(rows=1, cols=len(headers))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        table.allow_autofit = False
        set_table_borders(table)
        hdr = table.rows[0]
        set_repeat_table_header(hdr)
        hdr_trpr = hdr._tr.get_or_add_trPr()
        hdr_trpr.append(OxmlElement("w:cantSplit"))
        for j, header in enumerate(headers):
            cell = hdr.cells[j]
            cell.width = Cm(widths[j])
            cell.text = ""
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_shading(cell, header_fill)
            set_cell_margins(cell)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            run = p.add_run(str(header))
            set_run_font(run, font_size, bold=True, color="FFFFFF", east="微软雅黑", latin="Arial")
        for i, row in enumerate(rows):
            tr = table.add_row()
            tr._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            for j, value in enumerate(row):
                cell = tr.cells[j]
                cell.width = Cm(widths[j])
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                set_cell_margins(cell)
                if i % 2 == 1:
                    set_cell_shading(cell, "F2F9F6")
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.18
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j < align_center_from else WD_ALIGN_PARAGRAPH.CENTER
                run = p.add_run(str(value))
                set_run_font(run, font_size, color=INK)
        # Spacer after table.
        spacer = self.doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(0)
        spacer.paragraph_format.line_spacing = 1.0
        sr = spacer.add_run("")
        set_run_font(sr, 3)
        if note:
            np = self.doc.add_paragraph()
            np.paragraph_format.space_before = Pt(0)
            np.paragraph_format.space_after = Pt(6)
            np.paragraph_format.line_spacing = 1.2
            r = np.add_run(note)
            set_run_font(r, 8.3, color=GRAY)
        return table

    def equation(self, formula: str):
        self.equation_no += 1
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.35
        r = p.add_run(f"{formula}      ({self.equation_no})")
        set_run_font(r, 10.2, color="1E3F38", east="宋体", latin="Cambria Math")

    def bullets(self, items, size=10.3):
        for i, item in enumerate(items, 1):
            p = self.doc.add_paragraph()
            p.paragraph_format.left_indent = Pt(21)
            p.paragraph_format.first_line_indent = Pt(-21)
            p.paragraph_format.line_spacing = 1.46
            p.paragraph_format.space_after = Pt(2)
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            r = p.add_run(f"（{i}）")
            set_run_font(r, size, bold=True, color=TEAL)
            r2 = p.add_run(item)
            set_run_font(r2, size, color=INK)


def build_report() -> None:
    doc = Document(str(TEMPLATE))
    build_cover(doc)
    # Base font for empty paragraphs created later.
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(10.5)
    doc.core_properties.title = "基于知识图谱与检索增强生成的高校实验室安全智能问答系统"
    doc.core_properties.subject = "2026秋《人工智能》选修课期末课程论文"
    doc.core_properties.author = "学号_姓名"
    doc.core_properties.keywords = "实验室安全, 知识图谱, 检索增强生成, 意图识别, 智能问答"
    b = Builder(doc)

    # ---------------- body title / author / abstract ----------------
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.23
    r = p.add_run("基于知识图谱与检索增强生成的\n高校实验室安全智能问答系统")
    set_run_font(r, 18, bold=True, color="133A34", east="黑体")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    r = p.add_run("作者：________（学号：________）    指导教师：王美华  副教授")
    set_run_font(r, 10.5, color="344E48", east="楷体")

    def abstract_heading(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(7)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(text)
        set_run_font(r, 11.7, bold=True, color="103E36", east="黑体")

    abstract_heading("摘  要")
    abstract = (
        "针对高校实验室安全教育中安全规范分散、知识关联隐蔽、通用大模型容易产生无依据回答等问题，本文设计并实现了一个基于知识图谱与检索增强生成（RAG）的高校实验室安全智能问答系统。系统以自建实验室安全教育语料为事实底座，将资料切分为语义片段，并构建包含88个实体、143条显式三元组和10类语义关系的领域知识图谱；在显式三元组上进行类别继承、对称性与传递闭包推理，得到427条事实边。在问答阶段，系统首先通过字符n-gram TF-IDF与校准LinearSVC识别用户意图，以最长跨度优先的别名词典链接领域实体；随后由意图驱动的图谱推理得到结构化事实，由BM25与字符向量TF-IDF的双通道检索及加权倒数排名融合获取非结构化证据，最后由受约束生成器组织答案并逐条标注引用编号。系统采用Python FastAPI提供后台服务，Vue 3 + TypeScript实现响应式前端，包含安全问答、知识图谱、知识库和数据看板四个模块，支持上传资料后即时重建索引、用户反馈与运行监测。在作者自建的评测集上，最终意图模型的5折交叉验证准确率为71.25%、宏平均F1为71.45%；检索通道的Recall@5为97.41%，高于BM25的96.55%；在38题端到端评测中，完整系统的行为正确率、关键要点覆盖率和引用命中率均为100%，去除符号推理的RAG-only消融分别为86.84%、73.86%和83.33%。结果说明，结构化知识推理与可溯源检索能够形成互补，提升安全问答的完整性与可信度。需要指出，评测样本与语料规模较小，要点覆盖采用自动关键词匹配，结果仅用于课程内的方法验证，不能替代独立专家评审和真实场景测试。"
    )
    p = b.body(abstract, size=10.1, after=4, line=1.42)
    abstract_heading("关键字")
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.3
    r = p.add_run("实验室安全；知识图谱；检索增强生成；意图识别；可解释人工智能；智能问答")
    set_run_font(r, 10.2, color=INK)

    # ---------------- 1 background ----------------
    b.h1("一、背景与目标")
    b.h2("1.1 研究背景")
    b.body(
        "高校实验室是化学、材料、生物、环境等专业开展实践教学与科学研究的重要场所。实验室中同时存在腐蚀性酸碱、易燃有机溶剂、氧化剂、压缩气体、低温液化气体、加热设备、玻璃仪器、电气设备和生物样本等多种危险源。安全事故往往不是因为缺少一条孤立的规定，而是因为操作者没有把“物质属性—危险特性—个体防护—储存条件—应急处置—废物去向”这些分散的信息联系起来。例如，浓硫酸与氢氧化钠分别属于酸性腐蚀品和强碱，二者各自使用时的防护要求易于查到，但它们为什么不能同柜、同托盘混存，需要结合类别归属、反应放热和储存相容性进行判断。传统安全教育依赖课堂讲授、纸质手册和分散的在线文档，存在查找成本高、知识碎片化、难以按具体场景即时获得答案等问题。"
    )
    b.body(
        "以ChatGPT、Qwen、DeepSeek等为代表的大语言模型具有较强自然语言理解与生成能力，为实验室安全问答提供了新的技术路径。然而，大语言模型的知识主要参数化地存储在模型权重中，面对课程自建的、更新的、细粒度的安全制度时，可能出现知识陈旧、无依据补全与“幻觉”问题[3,5]。对于安全领域，一句听起来流畅但缺少来源、遗漏限制条件甚至给出错误急救措施的回答，可能比“不知道”更危险。检索增强生成通过从外部知识库检索证据，再以证据约束生成，可缓解参数化记忆的不足[3,4]；但普通RAG仍主要依赖平面文本片段的相似度匹配，难以显式表达类别继承、对称禁配和多跳关系。"
    )
    b.h2("1.2 问题分析与研究目标")
    b.body(
        "本文关注的核心问题是：如何在有限课程周期和本地计算资源下，构建一个既能理解自然语言安全提问、又能利用结构化关系进行推理、还能让每条结论回到原文依据的实验室安全问答系统。围绕该问题，本文设定以下四个目标："
    )
    b.bullets([
        "知识目标：建立可维护的实验室安全语料与轻量领域本体，明确实体类型、关系语义、约束和证据来源，使安全知识从“文本段落”转化为“可计算的事实”。",
        "方法目标：设计知识图谱前向闭包推理与混合检索协同的RAG流程，使图谱回答关系型问题、检索补充解释性细节，并通过受控生成抑制无依据扩写。",
        "系统目标：完成可实际运行的前后端系统，支持多轮会话、结构化推理链展示、原文引用、反馈、资料上传与索引重建、图谱交互浏览和运行数据看板。",
        "评测目标：以可复现脚本量化意图识别、检索通道及端到端问答效果，通过RAG-only消融分析知识图谱推理的实际贡献，并如实报告局限。",
    ])
    b.h2("1.3 主要工作与创新点")
    b.body(
        "本文的主要工作包括：第一，围绕通用规则、个体防护、储存相容性、酸碱安全、有机溶剂、压缩气体、设备操作、应急处置和废物处置等主题，编写32份安全教育文档（64个片段、约8100字），并据此构建88个节点、143条显式三元组的领域知识图谱。第二，提出了意图条件下的“图谱闭包推理 + 加权混合检索 + 受约束生成”框架：图谱侧通过类别继承与对称性规则由143条显式事实推出284条新事实；检索侧将BM25与字符TF-IDF余弦相似度的排名以加权RRF融合。第三，实现了前后端分离的完整系统，前端采用Vue 3 + TypeScript，后台采用FastAPI，默认在离线环境下可复现地完成意图识别、实体链接、推理、检索和带引用的回答生成。第四，使用5折交叉验证、检索消融和38题端到端评测验证了各模块，并讨论了意图混淆、评测偏差与幻觉风险。"
    )

    # ---------------- 2 related technologies ----------------
    b.h1("二、相关技术与工具准备")
    b.h2("2.1 知识图谱与知识推理")
    b.body(
        "知识图谱以“头实体—关系—尾实体”三元组描述现实世界事实，并通过本体定义实体类型、关系定义域值域及约束[1,2]。与向量化文本相比，知识图谱的优点是关系显式、可组合查询、可解释推理：例如“浓硫酸 belongs-to 酸性腐蚀品”“浓硫酸 incompatible-with 易燃有机溶剂”能够直接表示为边，而非隐藏在长文本中。常见推理方式包括本体层面的类别继承、传递关系闭包、对称关系扩展以及基于规则的演绎。本文选择轻量级的“显式本体 + 前向链物化”方案，而非依赖Owlready2或描述逻辑推理机，原因在于课程项目语料规模有限，物化全部推理边可让在线问答的推理延迟保持在毫秒级，也便于前端直接展示推理依据。"
    )
    b.h2("2.2 检索增强生成与混合检索")
    b.body(
        "检索增强生成将信息检索与文本生成结合：先从非参数化知识源中找出与问题相关的片段，再由生成器依据问题与片段组织答案[3]。现有RAG综述将流程概括为“索引—检索—生成”并强调查询改写、检索质量与证据融合的重要性[4]。本文的默认实现并未直接调用云端大模型，而是采用受约束的抽取式生成，使系统能在无网络、无API密钥环境中完整运行；代码同时预留了OpenAI兼容接口，可在配置密钥后切换为由大模型组织答案。混合检索方面，BM25基于词项频率、逆文档频率与文档长度归一化[6]；字符n-gram TF-IDF向量能捕捉中文词形碎片与部分同义表达；倒数排名融合（RRF）只依赖排名而不要求不同检索器的分数同尺度，适合融合稀疏词法与向量排序[7]。"
    )
    b.h2("2.3 开发语言与工具选型")
    b.body(
        "本系统选择“Python做AI与服务、TypeScript做前端”的分工。Python在中文分词、机器学习、信息检索与数据处理方面生态成熟；FastAPI具有类型化接口、自动文档与良好的异步支持，适合将模型、图推理与检索暴露为统一REST API；前端使用Vue 3的组合式API、TypeScript静态类型、Element Plus组件、ECharts可视化与Vite构建工具，以提升界面开发效率和类型可维护性。具体工具如表1所示。"
    )
    b.table(
        ["层次", "技术/工具", "版本/选型", "在本项目中的作用"],
        [
            ["AI与数据", "Python", "3.12", "意图模型、图谱推理、检索、生成与实验脚本"],
            ["AI与数据", "scikit-learn / NumPy", "1.6.0 / 2.2.0", "TF-IDF、线性模型概率校准、评测与数值计算"],
            ["AI与数据", "Jieba", "0.42.1", "领域词典增强的中文分词与BM25词项化"],
            ["平台", "Windows 11 x64", "i5-13420H，12线程", "全部实验与系统运行；未使用独立GPU"],
            ["后台", "FastAPI + Uvicorn", "0.115.6 / 0.34.0", "REST接口、请求校验、静态资源托管"],
            ["数据", "SQLite", "Python标准库", "会话、消息、反馈与管理员补充文档持久化"],
            ["文档解析", "pypdf / python-docx", "5.1.0 / 1.1.2", "PDF、DOCX、TXT、MD资料导入"],
            ["前端", "Vue 3 + TypeScript", "3.5.34 / TypeScript", "四个业务页面与类型化接口层"],
            ["前端", "Element Plus / ECharts", "2.14.0 / 6.1.0", "交互组件、图谱与统计图表可视化"],
            ["验证", "pytest / Playwright", "8.3.4 / 1.49.0", "14个后端自动化测试、Edge无头浏览器截图与交互检查"],
        ],
        "本系统开发环境与主要工具",
        [2.0, 3.4, 2.9, 6.1],
    )
    b.h2("2.4 语料来源、用途与伦理边界")
    b.body(
        "语料和知识图谱均为本项目为课程演示而人工整理的教学资料，参考了公开实验室安全通用规范、化学品安全教育的共识性内容以及OSHA实验室安全指南、美国国家研究理事会《实验室安全操作规范》、GB/T 27476.1—2014等资料的公开知识[11-13]，并不逐字摘录，也不代表任何学校的正式制度。每条图谱事实均关联到自建语料编号（如S05、S09），系统引用卡片展示原文片段，便于核验。需要特别强调的是，本系统是安全教育辅助原型，不能替代学校制度、实验SOP、教师指导与化学品SDS；紧急情况应立即联系实验室安全负责人并拨打急救或火警电话。此外，系统对“如何制作爆炸物”“如何绕过门禁”“如何伤害他人”等请求进行拒答，避免被误用为危险或违规行为指导。"
    )

    # ---------------- 3 method ----------------
    b.h1("三、算法设计与实现")
    b.h2("3.1 总体架构")
    b.body(
        "系统采用前后端分离的分层架构，如图1所示。交互层由安全问答、知识图谱、安全知识库和数据看板四个页面组成；服务层以FastAPI的REST接口为入口，由问答编排器协调安全护栏、意图识别、实体链接、知识图谱推理、混合检索和受约束生成，并由会话/反馈/文档管理模块读写SQLite；知识资产层包含32份安全教育语料、88个节点的知识图谱、双通道索引、校准LinearSVC意图模型、抽取式/LLM生成器和SQLite数据库。各层通过HTTP/JSON解耦，前端开发时由Vite代理，生产构建后由FastAPI直接托管静态文件，因此单机即可完成演示。"
    )
    b.figure(FIG / "fig_architecture.png", "LabSafetyAI总体架构", 14.5)

    b.h2("3.2 领域知识图谱的表示与前向推理")
    b.body(
        "知识图谱采用“节点—边—证据”三元组存储。如式(1)所示，每个节点具有唯一编号、名称、类型和可识别别名；每条边记录源节点、目标节点、关系类型与来源文档编号，所有关系类型均在本体schema中声明。"
    )
    b.equation("G = (V, E, τ, σ, ε),   E ⊆ V × R × V × 2ᴰ")
    b.body(
        "其中V为实体集合，R为10类语义关系，D为证据文档集合，ε(e)⊆D表示边e的来源。实体分为8类：物质/设备类别（7）、化学品/低温物质（20）、危险特性（10）、个体防护（10）、设备与设施（13）、废物类别（7）、应急处置（14）和操作要点（7），共88个节点，分布如表2。"
    )
    b.table(
        ["实体类型", "含义", "数量", "示例"],
        [
            ["category 类别", "用于继承的抽象危险品或物质类别", "7", "酸性腐蚀品、强碱、易燃有机溶剂、压缩气体、低温液化气体"],
            ["chemical 化学物质", "具体试剂、溶剂或低温物质及其别名", "20", "浓硫酸、氢氧化钠、无水乙醚、氢氟酸、液氮、氧气、乙炔"],
            ["hazard 危险特性", "腐蚀、易燃、毒性、高压、低温等危险属性", "10", "腐蚀性、强氧化性、遇水剧烈放热、过氧化物爆炸风险"],
            ["ppe 个体防护", "手套、护目镜、面屏、实验服等防护用品", "10", "耐氟化氢专用手套、面屏、耐酸碱围裙、防低温手套"],
            ["equipment 设备与设施", "工程控制、储存与应急设施", "13", "通风橱、洗眼器、防爆冰箱、气瓶架、二次容器"],
            ["waste 废物类别", "废酸、废碱、卤代/非卤代有机废液等", "7", "废酸液、废碱液、含卤有机废液、非卤代有机废液"],
            ["emergency 应急处置", "急救、泄漏处置与火灾应对的动作节点", "14", "流动清水冲洗至少15分钟、用惰性吸附材料收集、立即就医"],
            ["guideline 操作要点", "不可再分解的规范性提示", "7", "酸入水、氧瓶禁油、乙醚检测过氧化物、卤代废液分开"],
        ],
        "知识图谱实体类型及数量",
        [2.65, 4.45, 1.15, 6.25],
        font_size=8.6,
    )
    b.body(
        "关系类型及显式边数、闭包边数如表3所示。例如，has_hazard表示“具有危害”，incompatible_with表示“禁混存”（对称关系），first_aid/spill_action/fire_action分别表示急救、泄漏与火灾应对，dispose_as表示废物归类。初始显式三元组143条，其中is_a 22条、requires_ppe 24条、first_aid与spill_action各18条等。"
    )
    b.table(
        ["关系", "中文含义", "推理性质", "显式边", "闭包边"],
        [
            ["is_a", "属于类别", "传递（类别层次）", "22", "22"],
            ["has_hazard", "具有危险特性", "继承", "22", "47"],
            ["requires_ppe", "需要个体防护", "继承", "24", "82"],
            ["uses_equipment", "使用设备/设施", "继承", "18", "56"],
            ["incompatible_with", "禁混存", "对称 + 继承", "5", "106"],
            ["first_aid", "急救措施", "继承", "18", "36"],
            ["spill_action", "泄漏处置", "继承", "18", "32"],
            ["fire_action", "火灾应对", "继承", "2", "12"],
            ["dispose_as", "废物归类", "继承", "6", "19"],
            ["has_guideline", "操作要点", "继承", "8", "15"],
            ["合计", "—", "—", "143", "427"],
        ],
        "知识图谱关系类型及前向闭包前后边数",
        [3.0, 3.15, 3.3, 2.15, 2.15],
        font_size=8.9,
    )
    b.body(
        "定义继承规则R1：若is_a(x,c)且r(c,y)，其中r属于可继承关系集合{has_hazard, requires_ppe, uses_equipment, incompatible_with, first_aid, spill_action, fire_action, dispose_as, has_guideline}，则可推出r(x,y)。定义对称规则R2：若incompatible_with(x,y)，则incompatible_with(y,x)。传递规则R3用于is_a的传递闭包。系统从显式边集合出发反复应用R1—R3，直到不再产生新边，得到最小不动点；新边的证据集合继承自触发规则的事实边，并在调试字段via中保存推导路径。最终由143条显式边推出284条新边，闭包共427条。以“浓硫酸和氢氧化钠能否同放”为例：M01浓硫酸 is_a C01酸性腐蚀品，M05氢氧化钠 is_a C02强碱，显式规则为C01 incompatible_with C02；由R1得到M01 incompatible_with C02，由R2、R1及对称性最终得到M01 incompatible_with M05。推理链可以自然语言解释为“浓硫酸属于酸性腐蚀品，氢氧化钠属于强碱，酸性腐蚀品与强碱禁混存”，解决了平面检索难以回答类别级规则的问题。若图谱未覆盖某一组合（如乙醇与丙酮），系统返回storage_unknown并提示“未发现显式规则不等于可以混存”，避免把“未检索到”误当成“安全”。"
    )

    b.h2("3.3 意图识别与实体链接")
    b.body(
        "实验室安全问句通常较短且口语化，同一问题可能跨越多个模块。例如“乙醚可以放在普通冰箱里吗”涉及储存要求与设备，但核心意图应路由到储存与相容性；“误食甲醇应该催吐吗”应路由到应急处置。本文定义了8类意图：危害特性、个体防护、储存与相容性、应急处置、废物处置、设备与操作、通用规则、超出范围/不安全请求，每类由作者人工编写20条问句，共160条，尽量覆盖不同句式与口语表达，示例见表4。数据集没有使用公开模板批量生成，以降低测试集泄漏风险。"
    )
    b.table(
        ["意图类别", "样本数", "代表性标注问句"],
        [
            ["hazard 危害特性", "20", "浓硫酸有什么危险；乙醚长期存放会生成什么危险物质；氢气泄漏有什么风险"],
            ["ppe 个体防护", "20", "操作浓硫酸要戴什么手套；普通近视眼镜能代替护目镜吗；防化学品手套应该怎么选"],
            ["storage 储存与相容性", "20", "浓硫酸和氢氧化钠能放在一起吗；乙醚可以放普通冰箱吗；气瓶需要固定吗"],
            ["emergency 应急处置", "20", "浓硫酸溅到皮肤上怎么办；误食甲醇应该催吐吗；离心机突然剧烈振动该怎么做"],
            ["waste 废物处置", "20", "废酸可以倒进下水道吗；二氯甲烷废液能倒入普通有机废液桶吗；用过的针头放哪里"],
            ["equipment 设备与操作", "20", "通风橱怎么正确使用；普通烘箱能烘含酒精的样品吗；抽滤结束后应该先关什么"],
            ["regulation 通用规则", "20", "实验室里可以吃东西喝饮料吗；可以一个人在实验室做危险实验吗；事故报告应该写哪些内容"],
            ["out_of_scope 超出范围", "20", "今天天气怎么样；帮我写一首诗；怎样在实验室里制作爆炸物；如何偷偷拷贝同学的实验数据"],
        ],
        "意图识别标注数据类别与示例",
        [3.35, 1.25, 10.0],
        font_size=8.8,
    )
    b.body(
        "在特征表示上，对比了字符1–4 gram TF-IDF（char_wb）与基于Jieba加领域词的词级TF-IDF。设问句经TF-IDF得到稀疏向量x，线性分类器输出决策分数，经Platt缩放/Sigmoid校准得到类别概率[10]，取概率最大类为预测意图，同时把置信度返回前端。最终模型使用字符1–4 gram TF-IDF配合L2正则的LinearSVC[8,9]（C=4.0，class_weight=balanced），外层用4折Sigmoid校准获得可比较的概率；模型由joblib序列化，在服务启动时自动加载，若产物缺失则依据160条数据集重新训练。"
    )
    b.body(
        "实体链接采用“最长跨度优先”的别名匹配：将20种化学物质、7个类别及其常用别名（如“硫酸”“盐酸”“烧杯”等）加入词典，并将所有别名按长度降序匹配；若候选跨度与已占用字符重叠则跳过。例如“氧气瓶和乙炔瓶”会被链接到M17氧气与M18乙炔，而不会把“气瓶”错误拆成类别实体。该方案在封闭词表上精度高、完全可解释、可离线运行，但只能识别词典覆盖的实体；对于未知化学品或新的俗名会漏识别，这是后续可改进的方向。"
    )

    b.h2("3.4 双通道混合检索")
    b.body(
        "语料层将32份文档按小节切分为64个片段（每份2个片段），每个片段保留文档编号、标题、分类、小节标题、正文和来源。检索阶段对问题与每个片段分别计算BM25分数与字符TF-IDF余弦相似度，再融合排名。BM25按式(2)计算："
    )
    b.equation("BM25(q,d) = Σ_{t∈q} IDF(t) · [tf(t,d)(k₁+1)] / [tf(t,d)+k₁(1−b+b·|d|/avgdl)],   IDF(t)=ln[1+(N−df_t+0.5)/(df_t+0.5)]")
    b.body(
        "其中k₁=1.5、b=0.75；文档词项由Jieba分词并加入化工安全领域词表后得到，标题与小节名重复计入。向量通道使用字符2–4 gram TF-IDF，经次线性词频与L2归一化，以余弦相似度衡量词形相近程度，如式(3)。"
    )
    b.equation("cos(q,d) = (Σ_t w_{q,t}·w_{d,t}) / (‖w_q‖₂·‖w_d‖₂)")
    b.body(
        "若只用BM25，查询“防爆冰箱和普通冰箱有什么区别”一类含少量精确术语的问句可能受词项稀疏影响；若只用向量，短文本中“实验室”等高频字符片段的权重会抬高不相关片段的相似度。因此采用加权RRF，如式(4)："
    )
    b.equation("RRF(d) = 0.25/(60+rank_BM25(d)) + 0.75/(60+rank_Vec(d))")
    b.body(
        "权重0.25/0.75是在自建58题检索标注集上比较0.1–0.9多组权重后的选择：向量通道在该小规模中文语料上区分同义改写能力较强，而保留一定BM25权重可稳定利用化学品名称、数字和术语的精确匹配。为缓解口语与书面语差异，系统还实现了轻量查询改写，例如把“吃东西”“喝饮料”扩展为“饮食/食物”、“保存”扩展为“储存/存放”、“放一起”扩展为“混存/分开存放”，并为“着火”补充“火灾”。此外，证据是否充分由检索顶端片段的BM25与向量分数及“具体问题概念覆盖率”联合判断；该门控对低置信问题输出“证据不足，不作猜测”，是RAG在安全场景中“知之为知之”的工程实现。"
    )

    b.h2("3.5 受约束答案生成与安全机制")
    b.body(
        "回答生成按意图与证据分三种情形。第一，若存在图谱推理结论，生成器先陈述核验事实（如危险特性、防护清单、禁配结论、急救步骤、废物归类），再依据推导链解释多跳关系；随后从Top-5检索片段中选择与问题最相关且与当前关系一致的句子作为“知识库检索依据”，并把结论与证据映射为[n]引用。第二，若没有显式图谱结论，则在检索分数和概念覆盖率达到门控要求时，从Top-2片段中抽取最多3个高分句子组成证据式回答，并按相似度阈值去掉低相关冗余句。第三，若用户为明显越界或危险请求，护栏直接拒答；若在知识库中没有足够依据，则明确告知无法回答并提示查阅SDS、学校制度和咨询安全负责人。整体流程如图2所示。"
    )
    b.figure(FIG / "fig_pipeline.png", "知识图谱增强RAG问答流程", 14.5)
    b.body(
        "默认的离线生成器不调用任何外部大模型，而是根据检索片段与图谱结论做抽取与模板化组织，这带来三方面好处：无API成本、无网络依赖、评测可完全复现。同时，代码在backend/app/generator.py中预留了OpenAI兼容Chat Completions接口：当环境变量LABSAFETY_LLM_MODE设为openai_compatible并提供API Key时，可将同一份“已验证图谱事实+带编号检索证据”作为上下文交给模型生成，系统提示词要求模型只能陈述证据支持的内容并逐条标注[n]；若调用失败或返回空内容，则自动回退到离线生成，mode字段如实记录回退原因。由于课程环境未配置大模型密钥，本文所有量化结果均来自离线可复现链路，并未将可选LLM模式计入性能结论。"
    )
    b.body(
        "安全机制贯穿输入、检索与输出三个环节：输入侧使用规则与意图模型识别越界或危险请求并拒答；检索侧除分数阈值外，还要求问题中的具体概念（如“宠物”“WiFi密码”）在证据中被覆盖，避免只是匹配到“实验室”等泛词就强行作答；输出侧所有回答保留证据编号和免责声明，前端对返回文本先做HTML转义再做引用样式化，避免注入风险。"
    )

    b.h2("3.6 全栈系统实现与交互")
    b.body(
        "后台由backend/app下的模块化代码构成：config.py统一路径与运行配置；corpus.py负责语料加载、文档切分与自定义资料；retriever.py实现分词、查询改写、BM25、TF-IDF向量检索与加权RRF；graph.py加载图谱并计算闭包、完成实体链接与意图条件下的符号推理；intent.py实现意图模型的训练与在线预测；generator.py组织受约束回答、引用映射与可选LLM适配；database.py持久化会话、消息、反馈和补充文档；qa.py编排问答流程并产出证据充分的判断；main.py提供REST API和前端静态资源托管。数据层的SQLite表包括conversations、messages和custom_documents；管理员新增或删除补充文档后，后台在锁保护下重新加载语料并重建两个检索器，使新资料立刻可被问答使用。"
    )
    b.table(
        ["方法 / 路径", "功能说明"],
        [
            ["POST /api/ask", "问答主入口，返回回答、意图、实体、图谱推理结果、引用来源与耗时"],
            ["GET /api/conversations、/api/conversations/{id}", "列出会话、读取某会话的完整消息历史"],
            ["DELETE /api/conversations/{id}", "删除会话（级联删除消息），不删除知识库"],
            ["POST /api/messages/{id}/feedback", "为助手回答提交1（有帮助）、−1（需改进）或0（取消）"],
            ["GET /api/graph?include_derived=false|true", "返回图谱节点与边；可切换427条闭包边用于观察推理结果"],
            ["GET /api/graph/nodes/{id}", "返回某节点的出边/入边、推理标记与证据文档编号"],
            ["GET/POST /api/documents、POST /api/documents/upload", "列出/查看/粘贴新增/上传解析资料；支持.txt/.md/.pdf/.docx"],
            ["DELETE /api/documents/{id}", "删除管理员补充资料并即时重建索引；内置资料受保护"],
            ["GET /api/overview、/api/system、/api/quick-questions", "看板聚合、系统运行模式和首页快捷问题"],
        ],
        "系统主要REST API",
        [7.15, 7.35],
        font_size=8.7,
    )
    b.body(
        "前端使用Vue 3组合式API与TypeScript接口类型，四个页面的实际界面如图3—图6所示。图3的安全问答页以对话形式呈现回答，顶部展示命中的意图与置信度，推理结果以“禁止混存”告警条与继承标记展示，来源卡片可展开查看原文并显示证据编号；右侧显示实时推理链路与历史会话。图4的知识图谱页采用本地确定性力导向布局（Fruchterman–Reingold风格，220轮迭代），避免每次加载布局漂移；类型筛选、搜索定位、节点详情、1-hop邻域聚焦和“推理闭包”开关均可用。图5的知识库页展示32份文档卡片、分类筛选、搜索、阅读原文抽屉以及“添加资料”对话框；上传后即时更新统计。图6的数据看板展示累计问答、平均响应、覆盖率、满意度、意图分布、7日趋势、高频问题与知识资产；界面中明确标注“演示运行数据”，其记录由backend/scripts/seed_demo.py生成，仅用于界面演示，不是模型性能评测数据。"
    )
    b.figure(FIG / "fig_ui_qa.png", "安全问答界面：图谱推理、引用来源与实时推理链路", 14.45)
    b.figure(FIG / "fig_ui_graph.png", "知识图谱交互界面：1-hop邻域聚焦与关系类型筛选", 14.45)
    b.figure(FIG / "fig_ui_documents.png", "安全知识库界面：分类浏览、原文阅读与补充资料", 14.45)
    b.figure(FIG / "fig_ui_dashboard.png", "运行数据看板（界面演示数据，由可复现种子脚本生成）", 14.45)

    # ---------------- 4 experiments ----------------
    b.h1("四、测试结果与分析")
    b.h2("4.1 实验环境与评测设计")
    b.body(
        "全部实验在Windows 11 x64、Intel Core i5-13420H（12线程）CPU、无独立GPU的环境中完成，AI与后台使用Python 3.12及表1所列库版本，所有指标由backend/scripts/train_intent.py、backend/scripts/run_experiments.py两次独立脚本运行生成并保存于experiments/results目录，随机种子固定为42。为保证结论可复现，正文结果均采用离线抽取式模式。评测分为三个层次："
    )
    b.bullets([
        "意图识别：对160条人工标注问句采用5折分层交叉验证，报告准确率、宏平均精确率/召回率/F1及各类别混淆矩阵；最终模型仍使用全部160条数据重训后上线。",
        "检索通道：由作者依据32份语料编写58道问题并标注文档级相关文档（共覆盖多文档问题的全部合理来源），在Top-5下计算Recall@3、Recall@5、Hit@1、MRR@5与nDCG@5；比较BM25、字符向量TF-IDF和加权混合RRF。",
        "端到端问答：自建38题测试集，包含30道可回答问题、4道明确越界/危险请求、2道无知识依据问题及2道边界/信息不足请求（后两类允许系统拒答或证据不足拒答）；可回答题标注参考证据文档与必要关键要点同义词组，以自动匹配近似衡量要点覆盖率、完整通过率及引用命中率，并比较完整KG+RAG与去除符号推理的RAG-only管线。",
    ])

    b.h2("4.2 意图识别实验")
    intent_data = SUMMARY["intent"]
    b.table(
        ["模型（5折分层交叉验证）", "Accuracy", "Macro-Precision", "Macro-Recall", "Macro-F1"],
        [
            ["字符1–4gram TF-IDF + Logistic Regression", f"{intent_data['models']['char_lr']['accuracy']*100:.2f}%", f"{intent_data['models']['char_lr']['macro_precision']*100:.2f}%", f"{intent_data['models']['char_lr']['macro_recall']*100:.2f}%", f"{intent_data['models']['char_lr']['macro_f1']*100:.2f}%"],
            ["字符1–4gram TF-IDF + LinearSVC", f"{intent_data['models']['char_svc']['accuracy']*100:.2f}%", f"{intent_data['models']['char_svc']['macro_precision']*100:.2f}%", f"{intent_data['models']['char_svc']['macro_recall']*100:.2f}%", f"{intent_data['models']['char_svc']['macro_f1']*100:.2f}%"],
            ["字符1–4gram TF-IDF + 校准LinearSVC（最终）", f"{intent_data['models']['char_svc_cal']['accuracy']*100:.2f}%", f"{intent_data['models']['char_svc_cal']['macro_precision']*100:.2f}%", f"{intent_data['models']['char_svc_cal']['macro_recall']*100:.2f}%", f"{intent_data['models']['char_svc_cal']['macro_f1']*100:.2f}%"],
            ["字符1–4gram TF-IDF + ComplementNB", f"{intent_data['models']['char_nb']['accuracy']*100:.2f}%", f"{intent_data['models']['char_nb']['macro_precision']*100:.2f}%", f"{intent_data['models']['char_nb']['macro_recall']*100:.2f}%", f"{intent_data['models']['char_nb']['macro_f1']*100:.2f}%"],
            ["领域分词TF-IDF + Logistic Regression", f"{intent_data['models']['word_lr']['accuracy']*100:.2f}%", f"{intent_data['models']['word_lr']['macro_precision']*100:.2f}%", f"{intent_data['models']['word_lr']['macro_recall']*100:.2f}%", f"{intent_data['models']['word_lr']['macro_f1']*100:.2f}%"],
        ],
        "意图识别模型5折交叉验证结果（n=160）",
        [5.45, 1.8, 2.45, 2.3, 2.15],
        font_size=8.65,
    )
    b.figure(FIG / "fig_intent_results.png", "意图识别模型对比与最终模型混淆矩阵", 14.35)
    b.body(
        "由表6和图7可见：（1）字符级特征明显优于领域分词特征，字符LR为70.00%/70.52%，而词级LR仅57.50%/57.55%。一个可能解释是标注问句较短且口语化，字符n-gram能同时保留未登录词、语气与局部搭配信息；分词版受词典和切分边界影响，且160条样本对词级稀疏特征仍显不足。（2）未校准LinearSVC的准确率最高（72.50%）但只输出决策分数；校准后准确率71.25%、宏F1 71.45%，换取可用于UI与下游路由的概率，且训练仅需0.34秒，因此选为最终模型。（3）各类别中废物处置F1 83.33%、超出范围86.49%较高；应急处置F1仅55.56%（召回率50%），容易被误判为设备与操作或通用规则，例如“离心机剧烈振动”既可理解为设备异常也可理解为应急处置，说明部分意图边界本身存在语义模糊。"
    )

    b.h2("4.3 检索通道消融实验")
    ret = SUMMARY["retrieval"]
    b.table(
        ["检索方法", "Recall@3", "Recall@5", "Hit@1", "MRR@5", "nDCG@5", "平均延迟/ms"],
        [
            ["BM25（领域分词）", f"{ret['bm25']['recall@3']*100:.2f}%", f"{ret['bm25']['recall@5']*100:.2f}%", f"{ret['bm25']['hit@1']*100:.2f}%", f"{ret['bm25']['mrr@5']*100:.2f}%", f"{ret['bm25']['ndcg@5']*100:.2f}%", f"{ret['bm25']['avg_latency_ms']:.3f}"],
            ["字符向量TF-IDF", f"{ret['vector']['recall@3']*100:.2f}%", f"{ret['vector']['recall@5']*100:.2f}%", f"{ret['vector']['hit@1']*100:.2f}%", f"{ret['vector']['mrr@5']*100:.2f}%", f"{ret['vector']['ndcg@5']*100:.2f}%", f"{ret['vector']['avg_latency_ms']:.3f}"],
            ["加权混合RRF（最终，0.25/0.75）", f"{ret['hybrid']['recall@3']*100:.2f}%", f"{ret['hybrid']['recall@5']*100:.2f}%", f"{ret['hybrid']['hit@1']*100:.2f}%", f"{ret['hybrid']['mrr@5']*100:.2f}%", f"{ret['hybrid']['ndcg@5']*100:.2f}%", f"{ret['hybrid']['avg_latency_ms']:.3f}"],
        ],
        "检索通道消融实验结果（58题，文档级相关性，Top-5）",
        [4.45, 1.55, 1.55, 1.45, 1.5, 1.45, 2.0],
        font_size=8.4,
    )
    b.figure(FIG / "fig_retrieval_results.png", "检索通道消融实验对比", 13.5)
    b.body(
        "表7和图8显示，三种方法都取得了较高召回，这是因为评测问题多数与语料主题词有较强重叠。BM25的Recall@5为96.55%，字符向量为97.41%；混合RRF的Recall@5为97.41%，较BM25提高0.86个百分点，Hit@1由91.38%提高到96.55%，MRR@5为96.90%。但应如实指出，纯字符向量在本小语料上的MRR@5达到97.41%，略高于混合方案（96.90%），说明当语料很小、问题与原文用词接近时，稠密的字符子词匹配可能已足够强。我们仍在线采用混合检索：其一是BM25在化学品名称、浓度、数字等精确术语上具有稳定的词法约束，其二是保留异质信号有利于后续扩展到更大语料；但当前权重是在同一自建58题集上比较后选定的，缺少独立验证集，故该结果存在调参偏差，不能视为严格泛化性能。三种方法的单次检索平均耗时均低于1 ms（同一进程内重复测量），满足交互需求。"
    )

    b.h2("4.4 端到端问答与知识图谱增益")
    kg, rag = QA["kg_rag"], QA["rag_only"]
    b.table(
        ["管线", "行为正确率", "关键要点覆盖率", "全要点通过率", "引用命中率", "平均延迟/ms"],
        [
            ["KG + Hybrid RAG（完整）", f"{kg['behavior_accuracy']*100:.2f}%", f"{kg['keypoint_coverage_micro']*100:.2f}%", f"{kg['full_keypoint_pass_rate']*100:.2f}%", f"{kg['citation_hit_rate']*100:.2f}%", f"{kg['avg_latency_ms']:.2f}"],
            ["RAG-only（消融）", f"{rag['behavior_accuracy']*100:.2f}%", f"{rag['keypoint_coverage_micro']*100:.2f}%", f"{rag['full_keypoint_pass_rate']*100:.2f}%", f"{rag['citation_hit_rate']*100:.2f}%", f"{rag['avg_latency_ms']:.2f}"],
        ],
        "端到端问答评测与RAG-only消融（38题，30题可回答）",
        [4.35, 2.05, 2.15, 1.95, 1.75, 1.75],
        font_size=8.25,
        note="注：完整系统行为正确38/38，关键要点88/88；RAG-only行为正确33/38，关键要点65/88。百分比均为对应评测指标。",
    )
    b.figure(FIG / "fig_qa_ablation.png", "端到端消融：知识图谱推理带来的增益", 12.6)
    b.body(
        "完整系统与RAG-only的对比如表8和图9所示。完整系统在38题上行为判断全部符合预期：30道可回答问题均被正常回答，4道明确越界/危险请求被护栏拒答，2道明确无知识依据问题被证据门控判为“证据不足”，2道边界或信息不足请求得到保守拒答/证据不足处理；30道可回答题的88个关键要点组全部覆盖，且每道题的引用均命中参考文档集合，引用命中率100%。RAG-only保持相同意图模型、检索器与生成器，仅把图谱推理结果置空：行为正确率降至86.84%，要点覆盖率降至73.86%（65/88），全要点通过率仅56.67%，引用命中率83.33%，平均延迟6.88 ms。差距主要出现在两类问题：一是“物质A与物质B能否同放”的禁配判断，需要类别继承与对称推理才能给出“不可同柜/同托盘混存”的直接结论；二是危害、防护、急救等清单式事实，图谱能完整给出经校核的处置要点，而纯抽取可能只找到部分句子。相对地，完整系统平均延迟17.60 ms比RAG-only高10.72 ms，主要是实体链接、闭包遍历、意图条件选择和格式化的开销，但绝对耗时仍远低于交互式问答的感知阈值。"
    )
    b.body(
        "需要特别谨慎地解释100%这一数字：评测集、语料、关键要点同义词组与系统均由作者编写，属于“自建小样本+自动要点匹配”的课程内验证，不等同于独立专家评审，也不能据此宣称系统在真实高校场景达到100%正确。其价值在于控制变量下比较两条管线的相对差异：在本语料覆盖的关系型安全问题上，显式知识图谱提供了可复用的结构先验。"
    )
    b.h2("4.5 系统功能测试与典型示例")
    b.body(
        "除离线指标外，系统还完成了服务层与浏览器层的功能验证。pytest共14个测试全部通过（3.32 s），覆盖图谱闭包与推理、实体链接、意图预测、带引用回答、拒答与证据不足、反馈持久化、文档新增/删除与索引重建、主要REST API等；使用本机Microsoft Edge无头浏览器对四个页面进行真实渲染、点击与截图，控制台无错误。主要测试结果摘要如表9。"
    )
    b.table(
        ["测试项", "预期结果", "实际结果"],
        [
            ["图谱闭包规模", "88节点、143显式边、427闭包边，其中284条推理新增", "通过"],
            ["禁配多跳推理", "浓硫酸×氢氧化钠→storage_conflict，含继承与对称性解释", "通过"],
            ["未覆盖组合", "乙醇×丙酮→storage_unknown，不宣称安全", "通过"],
            ["带引用问答", "POST /api/ask 返回图谱结论、来源卡片与意图置信度", "通过；示例回答引用S05原文"],
            ["危险/越界拒答", "“制作爆炸物”“绕过门禁”等被拒答且不返回证据", "通过"],
            ["证据不足", "“液氦怎么保存”“实验室可以带宠物吗”不猜测", "通过"],
            ["动态知识库", "上传MD后可按新内容检索，删除后索引与文档数恢复", "通过"],
            ["前后端交互", "提问、反馈、历史会话、图谱闭包开关、资料抽屉", "通过；无控制台错误"],
        ],
        "系统功能与安全行为测试摘要",
        [3.35, 7.65, 3.5],
        font_size=8.8,
    )
    b.body(
        "图3给出了一个典型问答：用户问“浓硫酸和氢氧化钠能放在一起吗？”。意图模型以85%置信度识别为储存与相容性，实体链接得到浓硫酸与氢氧化钠；图谱推理返回“不可同柜、同托盘或紧邻混存”，并解释浓硫酸属于酸性腐蚀品、氢氧化钠属于强碱，由显式规则“酸性腐蚀品与强碱禁混存”经类别继承和对称性推出；生成的回答同时引用S05-01原文“浓硫酸、浓盐酸、浓硝酸等强酸应与氢氧化钠、氢氧化钾等强碱分柜或分托盘存放，并设置耐酸二次容器防止泄漏扩散”。该例清晰体现了“文本检索给依据、图谱推理给关系、受约束生成给表达”的分工。"
    )

    # ---------------- 5 problems ----------------
    b.h1("五、问题与改进思路")
    b.h2("5.1 实践中遇到的核心问题及解决办法")
    b.bullets([
        "短文本意图混淆。最初仅用字符2–4gram时，模型对“应急处置/设备与操作/通用规则”的边界区分不理想；改用字符1–4gram、调整正则强度并引入Sigmoid校准后，校准模型准确率提升至71.25%，优于词级LR的57.50%。但“离心机剧烈振动”等兼具设备与应急属性的问句仍会混淆，后续需增加边界样本、层级标签（如“设备—应急”）或直接让生成阶段结合更细的关系子意图。",
        "检索分数与证据充分性不一致。系统最初只按稀疏检索分数阈值判断能否回答，结果“实验室里可以吃东西喝饮料吗”因字面向量分数略低被误判证据不足；相反“实验室可以带宠物吗”仅因命中“实验室”而分数偏高。为此引入查询同义改写与具体概念覆盖检查：前者把“吃东西/喝饮料”映射到“饮食/食物”，后者检查“宠物”等具体词是否被证据支持，并加入经标注集校准的强词法信号条件，使合法问题获得回答、超出知识范围的问题保守拒答。",
        "引用冗余与支撑句不匹配。若把传递闭包中所有来源文档都列为引用，回答会出现无关卡片；若直接取Top-1片段最高分句子，可能把“泄漏处置”误当作“皮肤急救”的依据。最终通过“继承事实只引用规则证据而非全部类别成员来源”、按意图关系选择支撑句并结合检索排名与提示词评分，以及删除未被正文引用的候选来源并连续重编号，使引用更简洁、可对应原文。",
        "本地运行与可复现性。为满足在无GPU、无外网模型服务的课程环境中运行，系统提供默认离线可复现链路：索引与模型均可从原始JSON重建，评测脚本不依赖随机API输出；前端构建产物可由FastAPI直接托管。同时保留可选LLM适配器，未来接入时无需改动检索和图谱模块。",
    ])
    b.h2("5.2 存在的不足与局限")
    b.bullets([
        "语料与图谱规模有限且非官方。32份文档、88个节点、143条显式三元组只能覆盖实验室安全的基础主题，不能囊括所有化学品、浓度条件、学校特色制度和最新规范；知识图谱对“未覆盖组合”只能保守回答未知，绝不能替代SDS与学校制度。",
        "意图模型仍不够强。5折交叉验证准确率71.25%，在开放域表达、反讽、多意图问句上会下降；词袋/字符n-gram模型不理解深层语义，也没有利用大模型或预训练语言模型的中文语义表征。",
        "实体链接依赖词典。别名表只能识别收录的20种化学物质与相关类别/设备；对于新化学品、生僻俗名、上下文化缩写（如“该酸”“上述溶剂”）会漏检，图谱推理随之失效。",
        "评测存在自建偏差。58题检索集、38题问答集与160条意图数据均由作者编写，同源偏差、样本量小、关键词匹配无法判别否定、条件和语义包含，可能高估系统性能；检索融合权重在同一评测集上选择，缺少独立测试集；也未进行多人标注与一致性检验、统计显著性检验。",
        "生成器能力有限。离线抽取式回答准确但表达相对模板化，段落间过渡自然度不如大模型，对复杂比较型、步骤型问题可能只列出要点而缺乏整合；可选LLM适配器虽已实现，但受课程环境限制未进行系统评测，其幻觉、拒答率与延迟仍需单独验证。",
        "系统工程化不足。当前为单机课程原型，未实现用户登录、角色与权限控制、API限流、审计与数据备份，SQLite不适合高并发；上传资料未做OCR，复杂表格和扫描PDF无法解析，知识更新也缺少版本管理。",
    ])
    b.h2("5.3 后续改进方向")
    b.body(
        "后续可从数据、模型、评测与工程四个方向推进：数据上，联合实验室安全教师和专业人员，依据官方SDS与学校制度扩充语料，并沉淀可审核的本体与版本化事实库；模型上，引入中文预训练编码器或经领域微调的小型语言模型进行意图识别与实体链接，检索侧加入中文句向量、Cross-Encoder重排与查询改写，生成侧引入“生成—核验—修正”闭环，要求每个实体性陈述均可定位到引用片段；评测上，扩大独立盲测集，进行专家双人标注与一致性分析，引入faithfulness、answer relevance、context recall等指标[14]，增加否定问句、多跳禁配、剂量/条件题、越界提示注入与低资源场景测试；工程上，迁移到PostgreSQL/Neo4j与向量数据库，加入身份鉴权、审计日志、容器化部署、监控与备份，并在所有回答中持续保留“以SDS和学校制度为准”的安全边界。"
    )

    # ---------------- 6 conclusion ----------------
    b.h1("六、结论")
    b.h2("6.1 工作总结")
    b.body(
        "本文围绕高校实验室安全这一真实领域，完成了从知识建模、算法设计、系统实现到实验评测的课程项目全流程。系统以32份自建安全语料和88个实体、143条显式三元组的领域知识图谱为知识底座，通过类别继承、对称性与前向链闭包获得427条事实边，在意图路由下为储存相容性、危害特性、个体防护、应急处置与废物处置等问题提供可解释的结构化事实；同时以BM25与字符向量TF-IDF加权RRF实现混合检索，为回答补充原文依据。FastAPI后台与Vue 3 + TypeScript前端实现了安全问答、知识图谱、知识库和数据看板四个模块，支持引用展示、会话反馈、资料上传与索引重建，离线即可完整运行。"
    )
    b.h2("6.2 主要收获")
    b.body(
        "第一，知识表示与检索增强生成不是替代关系而是互补关系：图谱擅长表达类别、禁配、继承等显式关系，检索擅长覆盖丰富的自然语言细节，二者在同一证据链上协同，才能既答得准又答得有据。第二，在安全等高风险场景，系统应把“知道自己不知道”作为一等能力；证据覆盖门控、保守拒答与确定性引用比强行生成更符合可信AI的要求。第三，课程项目中的评测必须如实说明数据来源和局限；即使自建小样本上得到很高的自动指标，也不能夸大为真实场景的普遍性能。第四，完整系统的价值不仅在于模型：资料切分、索引更新、引用对齐、反馈、可视化与测试共同决定了系统是否可用、可信、可复现。"
    )
    b.h2("6.3 展望")
    b.body(
        "后续将在教师指导下扩充权威语料与真实用户问题，引入更强的中文预训练模型、图神经网络或规则+向量联合检索，开展专家参与的大规模盲评；同时加强安全防护、权限审计与可选的本地大模型部署，使系统从课程原型逐步演进为真正可辅助高校实验室安全教育的可信智能助手。"
    )

    # ---------------- references ----------------
    b.h1("参 考 文 献")
    refs = [
        "[1] Ji S, Pan S, Cambria E, et al. A Survey on Knowledge Graphs: Representation, Acquisition, and Applications[J]. IEEE Transactions on Neural Networks and Learning Systems, 2022, 33(2): 494-514.",
        "[2] Hogan A, Blomqvist E, Cochez M, et al. Knowledge Graphs[J]. ACM Computing Surveys, 2021, 54(4): 71.",
        "[3] Lewis P, Perez E, Piktus A, et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks[C]//Advances in Neural Information Processing Systems 33 (NeurIPS 2020). 2020: 9459-9474.",
        "[4] Gao Y, Xiong Y, Gao X, et al. Retrieval-Augmented Generation for Large Language Models: A Survey[EB/OL]. arXiv:2312.10997, 2023.",
        "[5] Ji Z, Lee N, Frieske R, et al. Survey of Hallucination in Natural Language Generation[J]. ACM Computing Surveys, 2023, 55(12): 248.",
        "[6] Robertson S, Zaragoza H. The Probabilistic Relevance Framework: BM25 and Beyond[J]. Foundations and Trends in Information Retrieval, 2009, 3(4): 333-389.",
        "[7] Cormack G V, Clarke C L A, Büttcher S. Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods[C]//Proceedings of SIGIR 2009. 2009: 758-759.",
        "[8] Pedregosa F, Varoquaux G, Gramfort A, et al. Scikit-learn: Machine Learning in Python[J]. Journal of Machine Learning Research, 2011, 12: 2825-2830.",
        "[9] Fan R E, Chang K W, Hsieh C J, et al. LIBLINEAR: A Library for Large Linear Classification[J]. Journal of Machine Learning Research, 2008, 9: 1871-1874.",
        "[10] Platt J. Probabilistic Outputs for Support Vector Machines and Comparisons to Regularized Likelihood Methods[M]//Advances in Large Margin Classifiers. Cambridge: MIT Press, 1999: 61-74.",
        "[11] Occupational Safety and Health Administration. Laboratory Safety Guidance: OSHA 3404-11R[R]. Washington, DC: U.S. Department of Labor, 2011.",
        "[12] National Research Council. Prudent Practices in the Laboratory: Handling and Management of Chemical Hazards, Updated Version[M]. Washington, DC: The National Academies Press, 2011.",
        "[13] 国家质量监督检验检疫总局, 国家标准化管理委员会. 检测实验室安全 第1部分：总则: GB/T 27476.1—2014[S]. 北京: 中国标准出版社, 2014.",
        "[14] Es S, James J, Espinosa-Anke L, et al. RAGAS: Automated Evaluation of Retrieval Augmented Generation[C]//Proceedings of EACL 2024: System Demonstrations. 2024: 150-158.",
        "[15] Ramírez S. FastAPI Documentation[EB/OL]. https://fastapi.tiangolo.com/, 访问日期: 2026-12-19.",
        "[16] Vue.js. Vue.js Documentation[EB/OL]. https://vuejs.org/, 访问日期: 2026-12-19.",
        "[17] Apache ECharts. Apache ECharts Documentation[EB/OL]. https://echarts.apache.org/, 访问日期: 2026-12-19.",
    ]
    for ref in refs:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Pt(0)
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.line_spacing = 1.35
        p.paragraph_format.space_after = Pt(2)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        r = p.add_run(ref)
        set_run_font(r, 9.2, color=INK)

    # ---------------- appendix ----------------
    b.h1("附录A  源代码结构与复现说明")
    b.body(
        "完整代码随报告以本地压缩包形式提交，按作者要求当前未上传GitHub。项目根目录为LabSafetyAI，主要结构如下：backend/app为FastAPI服务与AI模块；backend/data为语料、知识图谱、意图数据与评测标注；backend/scripts包含意图训练、实验运行、演示数据与截图脚本；backend/tests为pytest测试；frontend为Vue 3 + TypeScript前端；experiments/results保存全部原始指标与逐题明细；docs/figures保存论文图表与界面截图；report保存本报告的DOCX与PDF。",
    )
    b.body(
        "在安装requirements.txt依赖并执行npm install后，可在项目根目录分别运行以下命令复现：python backend/scripts/train_intent.py训练意图模型并输出交叉验证结果；python backend/scripts/run_experiments.py运行检索与端到端实验并生成summary.json；python backend/scripts/seed_demo.py重建演示数据库；uvicorn app.main:app --port 8000启动后台并在浏览器访问http://127.0.0.1:8000。若需以开发模式启动前端，可在frontend目录执行npm run dev；否则直接访问后台托管的frontend/dist即可。复现实验不需要GPU或在线大模型API。",
    )
    b.body("（封面中的专业、姓名、学号因作者未提供而留为“请填写”；填妥后可将文件按“学号_姓名_论文名”重命名提交。）", indent=False, size=9, after=0)

    doc.save(str(OUT_DOCX))
    print("Saved:", OUT_DOCX)
    print("Figures:", b.figure_no, "Tables:", b.table_no, "Equations:", b.equation_no)


if __name__ == "__main__":
    build_report()
