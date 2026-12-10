# 健康风险评估：数据库设计说明

## 1. 选型

项目原有持久化只有 Neo4j、ChromaDB 与文件，没有关系型数据库。
本模块新增 **SQLite 单文件库**（Python 标准库 `sqlite3`，无新增依赖），
默认路径 `backend/data/health_assessment.db`，可用 `.env` 的 `ASSESSMENT_DB_PATH` 覆盖。

- 该文件含用户填写的评估内容，已在 `.gitignore` 中排除（`backend/data/*.db*`）；
- 启用 `WAL` 与外键约束；每次请求使用短连接、短事务；
- 表结构版本记录在 `health_assessment_meta.schema_version`（当前 `1`）。

## 2. 表结构

### health_assessment_records（评估记录）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | TEXT PK | `HAR-` + 12 位随机串 |
| `session_id` | TEXT | 匿名会话（uuid4 hex），不是真实身份 |
| `assessment_type` | TEXT | `migraine` / `insomnia` / `gerd` |
| `graph_disease_id` | TEXT NULL | 对应图谱疾病节点（失眠为 NULL） |
| `status` | TEXT | `draft` / `evaluated` / `reported` / `failed` |
| `questionnaire_version` | TEXT | 问卷版本（可追溯） |
| `rule_version` | TEXT | 规则版本（可追溯） |
| `age` | INTEGER NULL | 仅用于适用人群判断 |
| `sex` | TEXT NULL | 可选 |
| `duration` | TEXT NULL | 症状持续时间（用户填写） |
| `created_at` / `updated_at` | TEXT | ISO 8601（本地时间，秒级） |

索引：`idx_ha_records_session (session_id, created_at DESC)`。

### health_assessment_symptoms（结构化症状）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | INTEGER PK | |
| `record_id` | TEXT FK | 级联删除 |
| `symptom_name` | TEXT | 用户确认后的名称 |
| `graph_entity_id` | TEXT NULL | `SYM-xxx`；未匹配为 NULL |
| `duration` / `frequency` / `severity` | TEXT NULL | 用户填写 |
| `extraction_source` | TEXT | `llm` / `keyword` / `manual` |
| `confirmed` | INTEGER | 1=用户已确认 |
| `raw_text` | TEXT NULL | 未匹配时的原始表述 |
| `created_at` | TEXT | |

### health_assessment_answers（问卷答案）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | INTEGER PK | |
| `record_id` | TEXT FK | 级联删除 |
| `question_id` | TEXT | 题目 ID |
| `answer_value` | TEXT | JSON 编码的答案（字符串/数组/数值） |
| `created_at` | TEXT | |

唯一约束 `(record_id, question_id)`，重复提交换写。

### health_assessment_reports（报告）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | INTEGER PK | |
| `record_id` | TEXT FK UNIQUE | 一条记录一份报告 |
| `risk_level` | TEXT | **规则引擎产出**，LLM 不写此列 |
| `rule_result` | TEXT | 规则引擎完整输出（JSON） |
| `evidence` | TEXT | 图谱 + 文本证据（JSON） |
| `report_content` | TEXT NULL | 九段式报告（JSON），含模型解释 |
| `llm_status` | TEXT | `pending` / `ok` / `unavailable` |
| `llm_error` | TEXT NULL | 失败原因（脱敏后的错误描述） |
| `created_at` / `updated_at` | TEXT | |

> 设计要点：`risk_level` 与 `report_content` 分列。重新生成解释只更新 `report_content`，
> 不可能覆盖等级；规则结果可独立读出用于核对。

### health_assessment_rules（规则快照）

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | INTEGER PK | |
| `assessment_type` | TEXT | 项目 ID |
| `rule_code` | TEXT | 规则编号 |
| `rule_description` | TEXT | 规则描述 |
| `rule_expression` | TEXT | 触发条件（JSON） |
| `rule_source` | TEXT | 规则来源 |
| `rule_version` | TEXT | 版本 |
| `enabled` | INTEGER | 是否启用 |
| `updated_at` | TEXT | |

唯一约束 `(assessment_type, rule_code, rule_version)`：新增版本不会覆盖旧版本，
历史记录仍可按 `rule_version` 找到当时的规则。

### health_assessment_meta（元信息）

| 字段 | 说明 |
|---|---|
| `schema_version` | 表结构版本 |
| `initialized_at` | 初始化时间 |

## 3. 隐私

- 不保存姓名、手机号、证件号、精确住址等与评估无关的信息；
- 只保存评估必需的：年龄段（可选）、性别（可选）、症状描述、问卷答案；
- 记录按匿名会话隔离；删除记录会级联清除症状、答案与报告；
- 数据库文件不纳入版本库，公开仓库不含任何真实评估记录。

## 4. 升级方式

`repository.SCHEMA_VERSION` 变化时，在 `_ensure_schema` 中按版本递增执行迁移脚本；
当前版本为 1，尚无历史迁移。规则表按 `rule_version` 追加写入，不需要迁移。
