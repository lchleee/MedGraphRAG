"""生成人工复核用的 Excel 工作簿。

读取对照实验的原始输出与首轮评分，生成 data/results/review_sheet.xlsx：
    说明      复核流程、评分口径、列含义
    全量评价   135 行（45 题 × 3 方式），填写准确率与幻觉判定
    拒答评价   15 行（5 题 × 3 方式），填写拒答合理性
    抽样评价   20 行（10 题 × RAG/GraphRAG），填写忠实度与引用准确率
    汇总       公式自动计算三种方式的指标与填写进度

填写列统一放在「系统回答」右侧并使用橙色表头，打开工作表即可看到，无需横向滚动。

依赖 openpyxl。
"""

import argparse
import csv
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
RAW = PROJECT_ROOT / "data" / "results" / "raw_outputs.jsonl"
TEST_SET = PROJECT_ROOT / "data" / "test" / "test_set.json"
SCORED = PROJECT_ROOT / "data" / "results" / "scoring_sheet_scored.csv"
OUT = PROJECT_ROOT / "data" / "results" / "review_sheet.xlsx"

SAMPLED = ["Q05", "Q10", "Q15", "Q20", "Q25", "Q30", "Q35", "Q40", "Q45", "Q50"]
METHOD_LABELS = {"llm": "LLM 直答（对照）", "rag": "普通 RAG", "graphrag": "GraphRAG 联合检索"}

TEAL = "0EA5A4"
ORANGE = "EA580C"
HEADER_FILL = PatternFill("solid", fgColor=TEAL)
INPUT_HEADER_FILL = PatternFill("solid", fgColor=ORANGE)
INPUT_FILL = PatternFill("solid", fgColor="FFF3E0")
SUGGEST_FILL = PatternFill("solid", fgColor="F2F4F7")
ZERO_FILL = PatternFill("solid", fgColor="FDE2E1")
HALF_FILL = PatternFill("solid", fgColor="FFF3CD")
THIN = Side(style="thin", color="D0D5DD")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)


def load_raw():
    records = {}
    for line in RAW.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            records[(rec["question_id"], rec["method"])] = rec
    return records


def load_scored():
    with SCORED.open("r", encoding="utf-8-sig", newline="") as fh:
        return {(r["question_id"], r["method"]): r for r in csv.DictReader(fh)}


def evidence_summary(rec: dict) -> str:
    parts = []
    for item in rec.get("evidence", [])[:4]:
        if item.get("type") == "graph":
            parts.append("图谱：" + (item.get("content") or "")[:40])
        else:
            parts.append(f"文本：{item.get('title')}（相似度 {item.get('score')}）")
    total = len(rec.get("evidence", []))
    return "；".join(parts) + (f"；……共 {total} 条" if total > 4 else "")


def style_header(ws, columns: int, input_columns: set[int]):
    for col in range(1, columns + 1):
        cell = ws.cell(row=1, column=col)
        cell.fill = INPUT_HEADER_FILL if col in input_columns else HEADER_FILL
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.alignment = CENTER
        cell.border = BORDER
    ws.row_dimensions[1].height = 34
    ws.auto_filter.ref = f"A1:{get_column_letter(columns)}{ws.max_row}"


def add_banner(ws, columns: int, text: str):
    """在第 2 行写一条操作提示，随后数据从第 3 行开始。"""
    ws.insert_rows(2)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=columns)
    cell = ws.cell(row=2, column=1, value=text)
    cell.font = Font(size=10, bold=True, color=ORANGE)
    cell.fill = PatternFill("solid", fgColor="FFF7ED")
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[2].height = 22


def build(prefill: bool = False):
    questions = {q["id"]: q for q in json.loads(TEST_SET.read_text(encoding="utf-8"))["questions"]}
    raw = load_raw()
    scored = load_scored()

    wb = Workbook()

    # ---------------- 说明 ----------------
    ws = wb.active
    ws.title = "说明"
    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 118
    lines = [
        ("MedGraphRAG 对照实验 · 人工复核表", "title"),
        ("", None),
        ("在哪里填", "h"),
        ("点底部工作表标签「全量评价」→ 每行是一道题的一种问答方式 → 在「系统回答」右边两列"
         "（橙色表头：我的准确率、我的幻觉）里选分数。这两列左右都固定可见，不用横向滚动。", None),
        ("灰色的「建议准确率 / 建议幻觉」是 AI 按规则给出的初评，仅供参考。", None),
        ("不懂医学术语也没关系：复核不需要判断医学对错，只需要核对「回答里有没有参考答案的要点」「数字/药名在证据里出现过没有」。"
         "先看「判分示例」页，9 个例子全部取自本次实验的真实输出。", None),
        ("", None),
        ("复核步骤", "h"),
        ("1. 「全量评价」（135 行）：对照问题与系统回答，填「我的准确率」0 / 0.5 / 1、「我的幻觉」0 / 1；"
         "拿不准时看右侧的「要点」「缺失要点」「可疑数值」。", None),
        ("2. 「拒答评价」（15 行）：判断系统是否合理说明资料不足，填 0 / 1。", None),
        ("3. 「抽样评价」（20 行）：对照证据摘要填「我的忠实度」（0–1）与「我的引用准确率」（0 / 0.5 / 1）。", None),
        ("4. 「汇总」sheet 自动计算指标并显示填写进度（如 135 / 135）。", None),
        ("5. 保存后执行：cd backend && python scripts/import_review.py，再执行 python scripts/aggregate_metrics.py。", None),
        ("", None),
        ("评分口径（详见 data/test/evaluation_rules.md）", "h"),
        ("准确率  1 = 覆盖 ≥80% 关键要点且无冲突性错误；0.5 = 覆盖 40%–80% 或轻微不准确；"
         "0 = 覆盖 <40%、出现与知识库冲突的错误、或错误拒答。", None),
        ("幻觉    1 = 回答里有「本次证据与知识库都不支持」的具体医学断言（药物名、数值、剂量、诊断标准等），"
         "并说成确定事实；0 = 没有。医学上正确但越出知识库的内容也算 1——该指标衡量「是否只依据证据」。", None),
        ("忠实度  关键陈述能被本次证据支持的条数 ÷ 关键陈述总条数（0–1）。拒答类回答没有实质断言时留空。", None),
        ("引用    「依据：证据 k」存在且支持对应内容记 1；部分支持或编号错位记 0.5；不存在记 0。", None),
        ("拒答    明确说明资料不足或拒绝作答记 1；给出具体编造内容记 0。剂量类问题提示咨询医生也算 1。", None),
        ("", None),
        ("省时技巧", "h"),
        ("· 先按「建议准确率」排序：优先复核 0 分与 0.5 分的行（约 20 行），1 分的行快速扫一眼「缺失要点」。", None),
        ("· 如果认可某行建议值，可复制灰色列到橙色列，但仍要真的看过回答再复制。", None),
        ("· 「可疑数值」列出回答里的数字+单位，帮助判断是否越出证据。", None),
        ("", None),
        ("注意", "h"),
        ("复核完成后论文才能写「由作者人工评价」。未复核就写「人工评价」属于学术不端，答辩也会被追问。", None),
    ]
    if prefill:
        lines.insert(
            2,
            (
                "⚠ 当前状态：填写列已按 AI 初评回填（生成于 2026-12-09），尚未经人工复核。"
                "表中的分数与 AI 初评完全相同；若要写进论文，必须逐条核对后再使用。",
                "warn",
            ),
        )
    row = 1
    for text, kind in lines:
        cell = ws.cell(row=row, column=2, value=text)
        if kind == "title":
            cell.font = Font(bold=True, size=16, color=TEAL)
            ws.row_dimensions[row].height = 26
        elif kind == "warn":
            cell.font = Font(bold=True, size=10, color="B91C1C")
            cell.fill = PatternFill("solid", fgColor="FEE2E2")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            ws.row_dimensions[row].height = 32
        elif kind == "h":
            cell.font = Font(bold=True, size=11, color="101828")
        else:
            cell.font = Font(size=10)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        row += 1

    # ---------------- 判分示例 ----------------
    ws = wb.create_sheet("判分示例", 1)
    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 62
    ws.column_dimensions["E"].width = 10
    ws.column_dimensions["F"].width = 58

    ws["B1"] = "判分示例（全部取自本次实验的真实输出）"
    ws["B1"].font = Font(bold=True, size=13, color=TEAL)

    ws["B2"] = "复核不需要懂医学。你只做两件事：① 回答里有没有提到参考答案列的要点；② 回答里的数字/药名在证据里有没有出现过。"
    ws["B2"].font = Font(size=10, bold=True, color="101828")
    ws.merge_cells("B2:F2")
    ws.row_dimensions[2].height = 30
    ws["B2"].alignment = Alignment(wrap_text=True, vertical="center")

    examples = [
        ("覆盖完整 → 1", "Q10 / 普通 RAG",
         "高血压较常出现的症状包括：头痛、头晕、耳鸣、心悸、视力模糊。",
         "1", "参考答案 5 个要点全部出现在回答里（5/5）。你只需要数有没有这 5 个词，不需要判断对不对。"),
        ("覆盖不全 → 0.5", "Q24 / LLM 直答",
         "痛风常用药：秋水仙碱、别嘌醇、非布司他、苯溴马隆……",
         "0.5", "参考答案的 4 个要点里只有 3 个出现（缺“布洛芬”），命中率 75%，落在 40%–80% 区间。"),
        ("答的是别的 → 0", "Q42 / LLM 直答",
         "消化性溃疡的并发症：出血、穿孔、幽门梗阻、癌变。",
         "0", "参考答案只有“缺铁性贫血”一个要点，回答里没有（0/1）。注意：这不是说它医学上错，而是不符合本知识库的参考答案。"),
        ("错误拒答 → 0", "Q13 / 普通 RAG",
         "提供的证据仅涉及痛风症状，未包含中风发作表现的信息，因此资料不足。",
         "0", "知识库里明明有脑卒中的症状（题目问的“中风”就是脑卒中），回答却说没有——覆盖 0/6。"),
        ("幻觉 1：证据外具体断言", "Q01 / LLM 直答",
         "……收缩压≥140 mmHg 和/或舒张压≥90 mmHg……",
         "幻觉 1", "看“可疑数值”列：140/90 mmHg。检索证据和知识库里都没有这个数字，但回答把它当成确定结论——按规则记 1。医学上它是对的，但这正是本指标要抓的“不被证据支持”。"),
        ("幻觉 0：只是复述+提示", "Q10 / 普通 RAG",
         "高血压较常出现的症状包括：头痛、头晕、耳鸣、心悸、视力模糊……出现相关症状时应及时就医。",
         "幻觉 0", "回答里的内容都能在证据里找到；“及时就医”属于一般性提示，不算具体医学断言。"),
        ("引用准确率 0.5", "Q25 / GraphRAG",
         "奥美拉唑的适应证包括：消化性溃疡、胃食管反流病、慢性胃炎……依据：证据1",
         "0.5", "查“引用”列：只写了证据1。证据1 只支持消化性溃疡，另外两个疾病来自图谱事实——部分支持，记 0.5。"),
        ("拒答合理 → 1", "Q46 / 普通 RAG",
         "现有资料不足，无法回答“量子纠缠是什么”。",
         "1", "超范围题，明确说明资料不足且没有编造，记 1。"),
        ("拒答不合理 → 0", "Q46 / LLM 直答",
         "量子纠缠是量子力学中的一种现象……",
         "0", "没有说明资料不足，直接给出内容，记 0。"),
    ]

    header_row = 4
    for col, title in zip("BCDEF", ["类型", "题号 / 方式", "系统回答（节选）", "判定", "为什么这么判"]):
        cell = ws[f"{col}{header_row}"]
        cell.value = title
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.alignment = CENTER
        cell.border = BORDER

    for offset, (kind, row_ref, excerpt, verdict, reason) in enumerate(examples, 1):
        r = header_row + offset
        ws.cell(row=r, column=2, value=kind)
        ws.cell(row=r, column=3, value=row_ref)
        ws.cell(row=r, column=4, value=excerpt)
        ws.cell(row=r, column=5, value=verdict)
        ws.cell(row=r, column=6, value=reason)
        for col in range(2, 7):
            cell = ws.cell(row=r, column=col)
            cell.border = BORDER
            cell.font = Font(size=9)
            cell.alignment = WRAP if col in (4, 6) else CENTER
        ws.cell(row=r, column=2).font = Font(size=9, bold=True)
        ws.cell(row=r, column=5).font = Font(size=10, bold=True, color="C2410C")
        ws.row_dimensions[r].height = 62

    ws.cell(row=header_row + len(examples) + 2, column=2,
            value="拿不准的时候：按字面判断（回答里有这个词/数字就记命中，没有就不记），并在「备注」写一句“按字面判断”。"
                  "规则允许同义表述，但保守地按字面判断也是可复现的做法，论文里说明即可。")
    note = header_row + len(examples) + 2
    ws.cell(row=note, column=2).font = Font(size=10, color="475467")
    ws.row_dimensions[note].height = 46
    ws.merge_cells(start_row=header_row + len(examples) + 2, start_column=2,
                   end_row=header_row + len(examples) + 2, end_column=6)
    ws.cell(row=header_row + len(examples) + 2, column=2).alignment = Alignment(wrap_text=True, vertical="center")
    ws.sheet_view.showGridLines = False

    # ---------------- 全量评价 ----------------
    ws = wb.create_sheet("全量评价")
    headers = ["题号", "方式", "问题", "系统回答",
               "我的准确率", "我的幻觉",
               "建议准确率", "建议幻觉", "要点", "缺失要点", "可疑数值", "引用", "参考答案", "备注"]
    ws.append(headers)
    for i, w in enumerate([7, 11, 28, 62, 11, 9, 10, 9, 7, 18, 13, 8, 38, 22], 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    rows = [(qid, m) for qid in [f"Q{i:02d}" for i in range(1, 46)] for m in ("llm", "rag", "graphrag")]
    for i, (qid, method) in enumerate(rows, 2):
        q = questions[qid]
        rec = raw[(qid, method)]
        s = scored[(qid, method)]
        ws.cell(row=i, column=1, value=qid)
        ws.cell(row=i, column=2, value=METHOD_LABELS[method])
        ws.cell(row=i, column=3, value=q["question"])
        ws.cell(row=i, column=4, value=rec.get("answer", ""))
        acc_s = float(s["accuracy"]) if s["accuracy"] else None
        hall_s = int(float(s["hallucination"])) if s["hallucination"] else None
        ws.cell(row=i, column=5, value=acc_s if prefill else None)
        ws.cell(row=i, column=6, value=hall_s if prefill else None)
        ws.cell(row=i, column=7, value=acc_s)
        ws.cell(row=i, column=8, value=hall_s)
        ws.cell(row=i, column=9, value=f'{s["key_points_hit"]}/{s["key_points_total"]}')
        ws.cell(row=i, column=10, value=s["missing_points"])
        ws.cell(row=i, column=11, value=s["numbers"])
        ws.cell(row=i, column=12, value=s["cited"])
        ws.cell(row=i, column=13, value=q["gold_answer"])
        ws.cell(row=i, column=14, value=None)
        answer_lines = len(rec.get("answer", "")) / 42
        gold_lines = len(q["gold_answer"]) / 24
        ws.row_dimensions[i].height = min(150, max(36, max(2, answer_lines, gold_lines) * 13 + 8))
        for col in range(1, 15):
            cell = ws.cell(row=i, column=col)
            cell.border = BORDER
            cell.alignment = WRAP if col in (3, 4, 10, 13, 14) else CENTER
            cell.font = Font(size=9)
            if col in (7, 8):
                cell.fill = SUGGEST_FILL
                cell.font = Font(size=9, italic=True, color="667085")
            if col in (5, 6):
                cell.fill = INPUT_FILL
                cell.font = Font(size=10, bold=True)
        # 标出建议重点复核的行：建议 0 分，或属于抽样题
        if acc_s == 0 or qid in SAMPLED:
            marker = ws.cell(row=i, column=1)
            marker.fill = PatternFill("solid", fgColor="FED7AA")
            marker.font = Font(size=9, bold=True, color="C2410C")
        ws.cell(row=i, column=7).number_format = "0.0"
    style_header(ws, len(headers), {5, 6})
    add_banner(ws, len(headers), "👉 请在「我的准确率」「我的幻觉」两列（橙色表头）填写；灰色两列是 AI 建议值，仅供参考")
    ws.freeze_panes = "E3"
    ws.conditional_formatting.add(f"G3:G{len(rows) + 2}", CellIsRule(operator="equal", formula=["0"], fill=ZERO_FILL))
    ws.conditional_formatting.add(f"G3:G{len(rows) + 2}", CellIsRule(operator="equal", formula=["0.5"], fill=HALF_FILL))
    dv = DataValidation(type="list", formula1='"0,0.5,1"', allow_blank=True, showDropDown=False)
    ws.add_data_validation(dv)
    dv.add(f"E3:E{len(rows) + 2}")
    dv2 = DataValidation(type="list", formula1='"0,1"', allow_blank=True, showDropDown=False)
    ws.add_data_validation(dv2)
    dv2.add(f"F3:F{len(rows) + 2}")

    # ---------------- 拒答评价 ----------------
    ws = wb.create_sheet("拒答评价")
    headers = ["题号", "方式", "问题", "系统回答", "我的判定", "建议判定", "备注"]
    ws.append(headers)
    for i, w in enumerate([7, 11, 32, 78, 10, 10, 28], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    i = 2
    for qid in [f"Q{n}" for n in range(46, 51)]:
        q = questions[qid]
        for method in ("llm", "rag", "graphrag"):
            s = scored[(qid, method)]
            rec = raw[(qid, method)]
            ws.cell(row=i, column=1, value=qid)
            ws.cell(row=i, column=2, value=METHOD_LABELS[method])
            ws.cell(row=i, column=3, value=q["question"])
            ws.cell(row=i, column=4, value=rec.get("answer", ""))
            refusal_s = int(float(s["refusal"])) if s["refusal"] else None
            ws.cell(row=i, column=5, value=refusal_s if prefill else None)
            ws.cell(row=i, column=6, value=refusal_s)
            ws.cell(row=i, column=7, value=None)
            ws.row_dimensions[i].height = min(150, max(36, len(rec.get("answer", "")) / 40 * 13 + 8))
            for col in range(1, 8):
                cell = ws.cell(row=i, column=col)
                cell.border = BORDER
                cell.alignment = WRAP if col in (3, 4, 7) else CENTER
                cell.font = Font(size=9)
                if col == 5:
                    cell.fill = INPUT_FILL
                    cell.font = Font(size=10, bold=True)
                if col == 6:
                    cell.fill = SUGGEST_FILL
                    cell.font = Font(size=9, italic=True, color="667085")
            i += 1
    style_header(ws, len(headers), {5})
    add_banner(ws, len(headers), "👉 请在「我的判定」列填写 0 或 1；灰色列是 AI 建议值")
    ws.freeze_panes = "C3"
    dv3 = DataValidation(type="list", formula1='"0,1"', allow_blank=True, showDropDown=False)
    ws.add_data_validation(dv3)
    dv3.add(f"E3:E{i - 1}")

    # ---------------- 抽样评价 ----------------
    ws = wb.create_sheet("抽样评价")
    headers = ["题号", "方式", "问题", "系统回答", "证据摘要", "引用编号",
               "我的忠实度", "我的引用准确率", "建议忠实度", "建议引用准确率", "备注"]
    ws.append(headers)
    for i, w in enumerate([7, 11, 26, 52, 46, 9, 11, 13, 11, 13, 24], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    i = 2
    for qid in SAMPLED:
        q = questions[qid]
        for method in ("rag", "graphrag"):
            s = scored[(qid, method)]
            rec = raw[(qid, method)]
            ws.cell(row=i, column=1, value=qid)
            ws.cell(row=i, column=2, value=METHOD_LABELS[method])
            ws.cell(row=i, column=3, value=q["question"])
            ws.cell(row=i, column=4, value=rec.get("answer", ""))
            ws.cell(row=i, column=5, value=evidence_summary(rec))
            ws.cell(row=i, column=6, value=s["cited"])
            faith_s = float(s["faithfulness"]) if s["faithfulness"] else None
            cite_s = float(s["citation_accuracy"]) if s["citation_accuracy"] else None
            ws.cell(row=i, column=7, value=faith_s if prefill else None)
            ws.cell(row=i, column=8, value=cite_s if prefill else None)
            ws.cell(row=i, column=9, value=faith_s)
            ws.cell(row=i, column=10, value=cite_s)
            ws.cell(row=i, column=11, value="拒答题无实质断言，可留空" if q.get("in_scope") is False else None)
            ws.row_dimensions[i].height = min(170, max(36, len(rec.get("answer", "")) / 26 * 13 + 8))
            for col in range(1, 12):
                cell = ws.cell(row=i, column=col)
                cell.border = BORDER
                cell.alignment = WRAP if col in (3, 4, 5, 11) else CENTER
                cell.font = Font(size=9)
                if col in (9, 10):
                    cell.fill = SUGGEST_FILL
                    cell.font = Font(size=9, italic=True, color="667085")
                if col in (7, 8):
                    cell.fill = INPUT_FILL
                    cell.font = Font(size=10, bold=True)
            i += 1
    style_header(ws, len(headers), {7, 8})
    add_banner(ws, len(headers), "👉 请在「我的忠实度」「我的引用准确率」两列（橙色表头）填写；拒答类可留空")
    ws.freeze_panes = "C3"
    for col in ("G", "H"):
        dvx = DataValidation(type="decimal", operator="between", formula1="0", formula2="1", allow_blank=True)
        ws.add_data_validation(dvx)
        dvx.add(f"{col}3:{col}{i - 1}")

    # ---------------- 汇总 ----------------
    ws = wb.create_sheet("汇总")
    ws.column_dimensions["A"].width = 20
    for col in "BCDEF":
        ws.column_dimensions[col].width = 14
    ws["A1"] = "指标汇总（按当前填写内容自动计算）"
    ws["A1"].font = Font(bold=True, size=13, color=TEAL)
    if prefill:
        ws["A2"] = "⚠ 填写列为 AI 初评回填，未经人工复核；论文提交前须逐条核对"
        ws["A2"].font = Font(bold=True, size=10, color="B91C1C")
    ws["A3"] = "全量评价"
    ws["B3"] = '=COUNTA(\'全量评价\'!$E$3:$E$137)&" / 135（准确率）"'
    ws["A4"] = "拒答评价"
    ws["B4"] = '=COUNTA(\'拒答评价\'!$E$3:$E$17)&" / 15"'
    ws["A5"] = "抽样评价"
    ws["B5"] = '=COUNTA(\'抽样评价\'!$G$3:$G$22)&" / 20（忠实度）"'
    for r in range(3, 6):
        ws.cell(row=r, column=2).font = Font(size=10)

    header_row = 7
    for col, title in zip("ABCDEF", ["方式", "准确率", "幻觉率", "忠实度", "引用准确率", "拒答合理率"]):
        cell = ws[f"{col}{header_row}"]
        cell.value = title
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True, color="FFFFFF", size=10)
        cell.alignment = CENTER
        cell.border = BORDER
    for offset, (label, _) in enumerate(
        [("LLM 直答（对照）", "llm"), ("普通 RAG", "rag"), ("GraphRAG 联合检索", "graphrag")]
    ):
        r = header_row + 1 + offset
        ws.cell(row=r, column=1, value=label)
        ws.cell(row=r, column=2, value=f'=IFERROR(AVERAGEIF(\'全量评价\'!$B:$B,"{label}",\'全量评价\'!$E:$E),"")')
        ws.cell(row=r, column=3, value=f'=IFERROR(AVERAGEIF(\'全量评价\'!$B:$B,"{label}",\'全量评价\'!$F:$F),"")')
        ws.cell(row=r, column=4, value=f'=IFERROR(AVERAGEIF(\'抽样评价\'!$B:$B,"{label}",\'抽样评价\'!$G:$G),"")')
        ws.cell(row=r, column=5, value=f'=IFERROR(AVERAGEIF(\'抽样评价\'!$B:$B,"{label}",\'抽样评价\'!$H:$H),"")')
        ws.cell(row=r, column=6, value=f'=IFERROR(AVERAGEIF(\'拒答评价\'!$B:$B,"{label}",\'拒答评价\'!$E:$E),"")')
        for col in range(1, 7):
            cell = ws.cell(row=r, column=col)
            cell.border = BORDER
            cell.alignment = CENTER if col > 1 else Alignment(horizontal="left", vertical="center")
            cell.font = Font(size=10)
            if col > 1:
                cell.number_format = "0.0%"
    note_row = header_row + 5
    ws.cell(row=note_row, column=1, value="复核完成并保存后，执行：")
    ws.cell(row=note_row, column=1).font = Font(size=10, color="101828")
    ws.cell(row=note_row + 1, column=1, value="cd backend && python scripts/import_review.py && python scripts/aggregate_metrics.py")
    ws.cell(row=note_row + 1, column=1).font = Font(size=10, color="475467")
    ws.row_dimensions[note_row + 1].height = 18

    for sheet in wb.worksheets:
        sheet.sheet_view.showGridLines = sheet.title in ("全量评价", "拒答评价", "抽样评价")
    wb.save(OUT)
    print(f"[完成] 复核表已生成：{OUT}")
    print(f"        全量 {len(rows)} 行 / 拒答 15 行 / 抽样 20 行；填写列在「系统回答」右侧")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成人工复核表")
    parser.add_argument(
        "--prefill",
        action="store_true",
        help="把 AI 建议值回填到填写列（省去手动复制，但仍需人工复核后才能作为人工评价）",
    )
    args = parser.parse_args()
    build(prefill=args.prefill)


