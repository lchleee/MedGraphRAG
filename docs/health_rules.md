# 健康评估规则与问卷说明

> **重要声明**：本项目三个评估方向的问卷与阈值均为**演示版本**：
> 题目由项目作者自撰，未使用任何需授权量表的原文条目；
> 分值与阈值未经临床验证，不得作为临床诊断、用药或处置依据。

## 1. 量表核验结论

| 量表 | 结构 | 版权/授权 | 本项目处理 |
|---|---|---|---|
| **ID Migraine™** | 3 条目（恶心、畏光、活动受限），≥2 条阳性提示偏头痛可能 | 商标工具，使用需授权（可能涉及费用） | 仅参考「三条目」结构；题目自撰；不打 ID Migraine 名称、不给出可比分数 |
| **ISI（失眠严重程度指数）** | 7 条目，0–28 分，四档：0–7 / 8–14 / 15–21 / 22–28 | 版权属 Charles M. Morin，使用需授权 | 仅参考七条目维度与四档思路；题目自撰；`verification` 中说明不可与 ISI 分数换算 |
| **GerdQ** | 6 条目，0–18 分，≥8 分提示 GERD 可能性高 | 需授权 | 仅参考六条目与 0–18 分/8 分界的思路；题目自撰 |

核验来源（公开资料）：

- ISI 分级与版权说明：<https://www.healthquality.va.gov/guidelines/CD/insomnia/TrifectaInsomniaSeverityIndexFillable910162020.pdf>、
  <https://deploymentpsych.org/sites/default/files/member_resource/COP_Toolkit/Metrics_Series-Insomnia_Severity_Index_ISI.pdf>
- ID Migraine 结构：<https://www.scienceofmigraine.com/-/media/Themes/Amgen/ScienceOfMigraine/ScienceOfMigraine/documents/migraine-diagnosis-id-migraine-screening-tool.pdf>
- GerdQ 计分：<https://cde.nlm.nih.gov/formView?formId=562a8a76cee96e7c1db7ec17>

如需使用正式量表：取得授权后，把 `configs/questionnaires/*.json` 的题目替换为授权版本，
并在 `instrument.licenseStatus` 改为 `verified`、写明授权方，规则阈值同步更新。
代码无需改动（问卷与规则均为配置驱动）。

## 2. 评估项目与知识底座

| 项目 | ID | 图谱疾病节点 | 锚点症状 | 文本片段 |
|---|---|---|---|---|
| 偏头痛相关症状筛查 | `migraine` | `DIS-008 偏头痛` | 头痛 SYM-018、恶心 SYM-023、呕吐 SYM-024、畏光 SYM-019 | CH-0029～0032 |
| 失眠症状及严重程度评估 | `insomnia` | **无**（仅症状 SYM-070） | 失眠 SYM-070 等 | **无**（仅抑郁/焦虑/甲亢条目提及） |
| 胃食管反流相关症状筛查 | `gerd` | `DIS-021 胃食管反流病` | 反酸 SYM-025、烧心 SYM-027、胸痛 SYM-015、咳嗽 SYM-003、咽部异物感 SYM-028 | CH-0081～0084 |

失眠项目的缺口是**已知且被显式呈现**的：配置里 `graph.diseaseId = null` 并写明原因，
报告中「知识图谱关联」区会展示这条说明，不会假装存在疾病节点。

## 3. 规则配置结构

`configs/rules/<project>.json`：

```json
{
  "diseaseId": "migraine",
  "version": "0.1.0-demo",
  "status": "demo",
  "maxScore": 12,
  "exclusions": [
    { "code": "MIG-EX-AGE", "description": "…", "expression": {"question":"mig_age","op":"in","value":["lt18","gt65"]}, "advice": "…" }
  ],
  "redFlags": [],
  "scoring": [
    { "code": "MIG-S3", "description": "单次头痛持续 4–72 小时", "points": 2,
      "expression": {"question":"mig_duration","op":"eq","value":"4to72h"}, "source": "演示规则" }
  ],
  "levels": [
    { "level": "low", "label": "低", "min": 0, "max": 3, "summary": "…", "advice": "…" }
  ]
}
```

- `points` 支持固定分值（如 `2`）或 `"answer"`（取该题数值，用于 0–4 / 0–3 频率题）；
- 互斥规则无法求和得出上限，因此用 `maxScore` 显式声明；
- 分级区间必须连续覆盖 `0..maxScore`（有单元测试 `test_levels_cover_full_range`）。

### 条件运算符

`eq` `ne` `in` `not_in` `gt` `gte` `lt` `lte` `answered` `unanswered` `contains` `not_contains`，
可组合为 `{"all": [...]}` `{"any": [...]}` `{"not": {...}}`。
未作答的问题默认使条件为假（避免把缺失当成阳性）。

## 4. 危险信号（红旗）

统一放在 `configs/safety_flags.json`，跨项目共享：

| 规则 | 触发题 | 紧急度 | 处理 |
|---|---|---|---|
| `SAFE-RF-SUDDEN` | `mig_sudden=yes`（雷击样头痛） | emergency | 等级→ `urgent`，提示立即急诊 |
| `SAFE-RF-NEURO` | `mig_neuro=yes`（新发神经缺损） | emergency | 同上 |
| `SAFE-RF-FEVER` | `mig_fever=yes`（发热/颈强直） | emergency | 同上 |
| `SAFE-RF-PREGNANCY-HEADACHE` | `mig_pregnant=yes` | urgent | 等级至少 `high` |
| `SAFE-RF-ACUTE-INSOMNIA` | `ins_acute=yes` | emergency | `urgent` |
| `SAFE-RF-MOOD` | `ins_mood=yes`（自杀念头/严重抑郁） | emergency | `urgent`，提示心理专科/急救 |
| `SAFE-RF-BLEED` | `gerd_bleed=yes`（呕血/黑便） | emergency | `urgent` |
| `SAFE-RF-CHEST` | `gerd_chest=yes`（压榨样胸痛） | emergency | `urgent`，先排除心脏急症 |
| `SAFE-RF-DYSPHAGIA` | `gerd_dysphagia=yes` | urgent | ≥`high` |
| `SAFE-RF-WEIGHT` | `gerd_weight=yes` | urgent | ≥`high` |

红旗优先于评分：命中 `emergency` 时不再按得分解释等级，报告页顶部单独以红色告警展示。

## 5. 三个项目的评分设计（演示阈值）

### 偏头痛（`migraine`，满分 12）

| 规则 | 条件 | 分值 |
|---|---|---:|
| MIG-S1 | 每月发作 3–4 次或 ≥5 次 | 3 |
| MIG-S2 | 每月发作 1–2 次 | 1 |
| MIG-S3 | 单次持续 4–72 小时 | 2 |
| MIG-S4 / S5 | 头痛时经常 / 有时恶心 | 2 / 1 |
| MIG-S6 / S7 | 头痛时经常 / 有时怕光 | 2 / 1 |
| MIG-S8 / S9 | 头痛经常 / 有时影响工作生活 | 2 / 1 |
| MIG-S10 | 有视觉先兆 | 1 |

分级：0–3 低、4–7 中、8–12 高。
排除：年龄不在 18–64；头部外伤后头痛。

### 失眠（`insomnia`，满分 28）

7 道 0–4 分题（入睡困难频率、夜间醒来/早醒频率、睡眠满意度、日间功能影响、担忧程度、
日间情绪与注意力、他人是否察觉），每题取答案数值计分。
分级：0–7 低、8–14 中、15–21 较高、22–28 高。
排除：18 岁以下；疑似睡眠呼吸暂停；妊娠/哺乳期。

> 与 ISI 的关系：仅结构与四档思路相同，条目与措辞为自撰，**分数不可与 ISI 比较**。

### 胃食管反流（`gerd`，满分 18）

6 道 0–3 分题（烧心、反酸、上腹痛、恶心、夜间因反流醒来、自行服药频率）。
分级：0–7 低、8–11 中、12–18 高。
排除：18 岁以下。

> 与 GerdQ 的关系：仅参考六条目与 0–18 分、8 分界的思路，条目自撰，**不可互相换算**。

## 6. 版本与追溯

- 问卷 `version` 与规则 `version` 均为 `0.1.0-demo`，写入每条评估记录；
- 规则配置在评估时同步快照到 `health_assessment_rules`（按 `(类型, 规则号, 版本)` 唯一）；
- 修改阈值属于**配置变更**，应同时提升 `version` 并在本文件记录变更原因与来源。

## 7. 修改指引

1. 改问卷：编辑 `configs/questionnaires/<project>.json`（题目 ID 一经使用不要改名，
   否则历史记录无法对应）；
2. 改规则：编辑 `configs/rules/<project>.json`，保持 `levels` 覆盖 `0..maxScore`；
3. 改风险提示：编辑 `configs/safety_flags.json`；
4. 新增评估项目：在 `configs/diseases.json` 增加条目 + 同名问卷与规则文件；
   `graph.diseaseId` 必须指向真实存在的图谱实体，或显式写 `null` 并说明原因
   （有单元测试校验实体 ID 真实存在）。
5. 修改后重启后端（配置按文件 mtime 缓存，通常无需重启，但前端拿到的
   `questionCount` 等字段建议刷新页面）。
