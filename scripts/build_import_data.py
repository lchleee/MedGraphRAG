"""MedGraphRAG 种子数据构建脚本。

将精选种子数据（seed_data.py）展开为可直接导入 Neo4j / ChromaDB 的
规范化 JSON 文件，并进行结构校验与规模统计。

产出（写入 data/imported/）：
    entities.json   实体（疾病/症状/药品/检查）
    relations.json  关系（HAS_SYMPTOM / REQUIRES_TEST / INDICATED_FOR / HAS_COMPLICATION）
    chunks.json     医学文本片段（含来源元数据）
    aliases.json    中文别名 -> 标准实体 映射

统计报告（写入 data/results/build_report.json）。

用法（在项目根目录 MedGraphRAG/ 下）：
    python scripts/build_import_data.py
"""

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from seed_data import DISEASES, DRUGS, EXAMINATIONS, SYMPTOMS  # noqa: E402

IMPORT_DIR = PROJECT_ROOT / "data" / "imported"
RESULTS_DIR = PROJECT_ROOT / "data" / "results"

MSD_SOURCE_NAME = "默沙东诊疗手册（家庭版）"
MSD_SOURCE_URL = "https://www.msdmanuals.cn/home"

# MedlinePlus 已核对的主题页 slug（按疾病中文名索引）；未列出的疾病使用默沙东条目来源
MEDLINEPLUS_SLUGS = {
    "高血压": "hypertension",
    "2型糖尿病": "diabetestype2",
    "冠心病": "coronaryarterydisease",
    "心力衰竭": "heartfailure",
    "心房颤动": "atrialfibrillation",
    "脑卒中": "stroke",
    "偏头痛": "migraine",
    "癫痫": "epilepsy",
    "帕金森病": "parkinsonsdisease",
    "阿尔茨海默病": "alzheimersdisease",
    "流行性感冒": "influenza",
    "肺炎": "pneumonia",
    "支气管哮喘": "asthma",
    "慢性阻塞性肺疾病": "copd",
    "肺结核": "tuberculosis",
    "消化性溃疡": "pepticulcer",
    "胃食管反流病": "gerd",
    "甲状腺功能亢进症": "hyperthyroidism",
    "甲状腺功能减退症": "hypothyroidism",
    "痛风": "gout",
    "类风湿关节炎": "rheumatoidarthritis",
    "骨关节炎": "osteoarthritis",
    "骨质疏松症": "osteoporosis",
    "尿路感染": "urinarytractinfections",
    "肾结石": "kidneystones",
    "缺铁性贫血": "irondeficiencyanemia",
}

RELATION_SPECS = {
    "HAS_SYMPTOM": ("Disease", "Symptom"),
    "REQUIRES_TEST": ("Disease", "Examination"),
    "INDICATED_FOR": ("Drug", "Disease"),
    "HAS_COMPLICATION": ("Disease", "Disease"),
}

PREFIX = {"Disease": "DIS", "Symptom": "SYM", "Drug": "DRG", "Examination": "EXM"}


def disease_source(name_zh: str, name_en: str) -> tuple[str, str]:
    slug = MEDLINEPLUS_SLUGS.get(name_zh)
    if slug:
        return f"MedlinePlus 健康主题：{name_en}", f"https://medlineplus.gov/{slug}.html"
    return f"{MSD_SOURCE_NAME}：{name_zh}", MSD_SOURCE_URL


def build_entities() -> tuple[list[dict], dict[str, str]]:
    """构建实体列表，返回 (entities, name_zh -> entity_id 映射)。"""
    entities: list[dict] = []
    name_to_id: dict[str, str] = {}
    counters = {ptype: 0 for ptype in PREFIX}

    def add(ptype: str, name_zh: str, name_en: str, desc: str, aliases: list[str],
            source_name: str, source_url: str) -> None:
        counters[ptype] += 1
        eid = f"{PREFIX[ptype]}-{counters[ptype]:03d}"
        name_to_id[name_zh] = eid
        entities.append(
            {
                "id": eid,
                "type": ptype,
                "name_zh": name_zh,
                "name_en": name_en,
                "aliases": aliases,
                "desc": desc,
                "source_name": source_name,
                "source_url": source_url,
            }
        )

    for name, (en, desc, aliases) in SYMPTOMS.items():
        add("Symptom", name, en, desc, aliases, f"{MSD_SOURCE_NAME}：{name}", MSD_SOURCE_URL)
    for name, (en, desc, aliases) in DRUGS.items():
        add("Drug", name, en, desc, aliases, f"{MSD_SOURCE_NAME}：{name}", MSD_SOURCE_URL)
    for name, (en, desc, aliases) in EXAMINATIONS.items():
        add("Examination", name, en, desc, aliases, f"{MSD_SOURCE_NAME}：{name}", MSD_SOURCE_URL)
    for name, info in DISEASES.items():
        src_name, src_url = disease_source(name, info["en"])
        add("Disease", name, info["en"], info["desc"], info.get("aliases", []), src_name, src_url)

    return entities, name_to_id


def build_relations(name_to_id: dict[str, str]) -> tuple[list[dict], list[str]]:
    """构建关系列表，返回 (relations, errors)。"""
    relations: list[dict] = []
    errors: list[str] = []
    rel_id = 0

    def check(ptype: str, name: str) -> str | None:
        eid = name_to_id.get(name)
        if eid is None:
            errors.append(f"引用了不存在的{ptype}实体：{name}")
            return None
        return eid

    for dname, info in DISEASES.items():
        did = name_to_id[dname]
        targets = [("HAS_SYMPTOM", info["symptoms"], "Symptom"),
                   ("REQUIRES_TEST", info["exams"], "Examination"),
                   ("INDICATED_FOR", info["drugs"], "Drug"),
                   ("HAS_COMPLICATION", info["complications"], "Disease")]
        for rel_type, names, ptype in targets:
            for tname in names:
                tid = check(ptype, tname)
                if tid is None:
                    continue
                rel_id += 1
                relations.append(
                    {
                        "id": f"REL-{rel_id:04d}",
                        "type": rel_type,
                        "source_id": tid if rel_type == "INDICATED_FOR" else did,
                        "target_id": did if rel_type == "INDICATED_FOR" else tid,
                        "source_name": "MedGraphRAG 精选种子数据集",
                        "source_url": MSD_SOURCE_URL,
                    }
                )
    return relations, errors


def build_chunks(name_to_id: dict[str, str]) -> list[dict]:
    """按疾病生成概述/症状/检查/治疗四类文本片段（原创整理，非原文复制）。"""
    chunks: list[dict] = []

    def chunk_no() -> str:
        return f"CH-{len(chunks) + 1:04d}"

    for dname, info in DISEASES.items():
        did = name_to_id[dname]
        src_name, src_url = disease_source(dname, info["en"])
        common = {"document_id": did, "language": "zh",
                  "source_name": src_name, "source_url": src_url}

        chunks.append({**common, "chunk_id": chunk_no(),
                       "title": f"{dname}：疾病概述",
                       "content": f"{dname}（{info['en']}）：{info['desc']}"})

        syms = "、".join(info["symptoms"])
        chunks.append({**common, "chunk_id": chunk_no(),
                       "title": f"{dname}：常见症状",
                       "content": (f"{dname}较常出现的症状包括：{syms}。不同患者的表现可能存在差异，"
                                   "出现相关症状时应及时就医，由专业医务人员进行评估，避免自行判断病情。")})

        exams = "、".join(info["exams"]) if info["exams"] else "由医生根据病情选择"
        chunks.append({**common, "chunk_id": chunk_no(),
                       "title": f"{dname}：相关检查",
                       "content": (f"{dname}常用的辅助检查包括：{exams}。具体检查方案由医生根据"
                                   "患者的个体情况确定，检查结果需由专业人员进行解读。")})

        drugs = "、".join(info["drugs"]) if info["drugs"] else "具体治疗方案视病情而定"
        chunks.append({**common, "chunk_id": chunk_no(),
                       "title": f"{dname}：治疗与注意事项",
                       "content": (f"{dname}的治疗需由专业医务人员制定个体化方案，可能涉及的常用药物包括："
                                   f"{drugs}。请勿自行用药、停药或调整剂量；涉及药物使用、剂量与禁忌时，"
                                   "请务必咨询专业医务人员。")})
    return chunks


def build_aliases(entities: list[dict]) -> list[dict]:
    """生成「中文别名 -> 标准实体」映射（含标准名自身，用于词典匹配）。"""
    rows: list[dict] = []
    for e in entities:
        for alias in [e["name_zh"], *e["aliases"]]:
            rows.append({"alias": alias, "entity_id": e["id"], "entity_type": e["type"]})
    return rows


def validate(entities: list[dict], relations: list[dict], chunks: list[dict],
             aliases: list[dict]) -> list[str]:
    """结构校验：唯一性、引用完整性与关系方向约束。"""
    errors: list[str] = []
    ids = [e["id"] for e in entities]
    if len(ids) != len(set(ids)):
        errors.append("存在重复实体 id")
    type_of = {e["id"]: e["type"] for e in entities}
    for rel in relations:
        for role in ("source_id", "target_id"):
            if rel[role] not in type_of:
                errors.append(f"{rel['id']} 引用了不存在的 {role}: {rel[role]}")
        want_src, want_dst = RELATION_SPECS[rel["type"]]
        if type_of.get(rel["source_id"]) != want_src or type_of.get(rel["target_id"]) != want_dst:
            errors.append(f"{rel['id']} 的方向不符合 {rel['type']} 约定 ({want_src}->{want_dst})")
    if len({c["chunk_id"] for c in chunks}) != len(chunks):
        errors.append("存在重复 chunk_id")
    if any(a["entity_id"] not in type_of for a in aliases):
        errors.append("别名映射引用了不存在的实体")
    return errors


def main() -> int:
    entities, name_to_id = build_entities()
    relations, ref_errors = build_relations(name_to_id)
    chunks = build_chunks(name_to_id)
    aliases = build_aliases(entities)

    errors = validate(entities, relations, chunks, aliases) + ref_errors

    counts = {}
    for e in entities:
        counts[e["type"]] = counts.get(e["type"], 0) + 1
    rel_counts = {}
    for r in relations:
        rel_counts[r["type"]] = rel_counts.get(r["type"], 0) + 1

    report = {
        "entity_counts": counts,
        "relation_counts": rel_counts,
        "chunk_count": len(chunks),
        "alias_count": len(aliases),
        "errors": errors,
    }

    IMPORT_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    outputs = {
        "entities.json": entities,
        "relations.json": relations,
        "chunks.json": chunks,
        "aliases.json": aliases,
    }
    for fname, data in outputs.items():
        (IMPORT_DIR / fname).write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (RESULTS_DIR / "build_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== MedGraphRAG 种子数据构建 ===")
    print(f"实体：{counts}")
    print(f"关系：{rel_counts}")
    print(f"文本片段：{len(chunks)} 条；别名映射：{len(aliases)} 条")
    if errors:
        print(f"[失败] 校验发现 {len(errors)} 个问题：")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("[成功] 校验通过，已写入 data/imported/ 与 data/results/build_report.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
