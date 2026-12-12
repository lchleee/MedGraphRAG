# MedGraphRAG

**基于医学知识图谱增强 RAG 与规则推理的智能医学问答及多疾病健康风险评估系统。**

项目将医学知识图谱（Neo4j）与医学文本向量检索（ChromaDB）结合，提供 `LLM 直答`、`普通 RAG`、`GraphRAG`
三种可对比的问答方式，回答附带本次实际参与生成的检索证据与来源链接；并在此基础上新增
**健康风险评估**模块：用结构化问卷收集症状，由**规则引擎独立计算筛查等级**，再复用同一套图谱与
文本证据生成可溯源的说明报告。用于医学知识学习、一般信息查询与健康风险筛查演示。

> 本项目是《医学人工智能导论》课程作业原型，不是医疗器械或临床决策系统。
> 健康风险评估的问卷与规则均为**演示版本**，未经临床验证。

## 功能概览

| 模块 | 内容 |
|---|---|
| 医学问答 | 三种问答方式、证据与来源展示、**句子级证据定位**（模型句内编号 + 回答末尾“依据：”列表 + 系统句子对齐）、证据不足提示、意图识别与图谱实体识别 |
| 知识图谱 | 图谱概览、实体搜索（中文名/英文名/别名）、实体详情、邻居查询、ECharts 力导向子图 |
| 实验对比 | 实验设置与指标定义、三方法指标对比表与柱状图（已生成 150 次调用的实验数据） |
| 健康风险评估 | 偏头痛 / 失眠 / 胃食管反流三个评估方向：症状填写与 AI 提取确认、动态问卷、规则引擎定级、危险信号优先、图谱与文本证据、九段式报告、历史记录 |
| 数据与脚本 | 种子数据构建、Neo4j 导入、ChromaDB 重建、检索与模型连通性自检、对照实验与复核脚本 |

## 技术栈

- 后端：Python 3.11+、Flask 3、Neo4j 5（`neo4j` 驱动）、ChromaDB、Sentence Transformers（`BAAI/bge-small-zh-v1.5`）
- 大模型：OpenAI 兼容接口（默认 DeepSeek `deepseek-chat`），通过 `.env` 配置
- 前端：Vue 3 + TypeScript + Vite 6 + Element Plus + ECharts（基于 Geeker Admin 精简改造，MIT）

## 项目结构

```
MedGraphRAG/
├── backend/              # Flask 后端
│   ├── app/
│   │   ├── api/          # REST 接口（/api 前缀）：问答、图谱、实验、健康评估、健康检查
│   │   ├── services/     # 问答调度、图谱查询、向量检索、模型调用、别名匹配
│   │   │   └── health/   # 健康风险评估：问卷、规则引擎、知识证据、症状抽取、报告、SQLite 持久化
│   │   ├── utils/        # 统一响应结构
│   │   └── config.py     # 配置加载（读取根目录 .env）
│   ├── scripts/          # 导入/构建/自检脚本
│   ├── tests/            # 新增模块的单元与接口测试（标准库 unittest）
│   ├── data/             # ChromaDB 持久化 + 健康评估 SQLite（本地生成，不入库）
│   └── requirements.txt
├── frontend/             # Web 前端（详见 frontend/README.md）
├── data/
│   ├── raw/              # 原始资料（未再分发受限制数据）
│   ├── cleaned/          # 清洗后数据
│   ├── imported/         # 实体/关系/文本片段/别名映射（Neo4j 与 ChromaDB 的导入源）
│   ├── test/             # 测试问题与评价记录
│   └── results/          # 实验结果、指标汇总与评分记录
├── docs/                 # 项目文档（含健康评估的设计、接口、库表、规则与测试报告）
├── scripts/              # 种子数据与导入数据构建脚本
└── logs/                 # 运行日志
```

## 快速开始

### 1. 环境准备

Python 3.11+、Node.js 18+、Neo4j 5.x。仓库不包含 Neo4j 二进制，请从官方安装包安装；
本机开发时使用项目外的 `tools/neo4j-community-5.26.33`。

> ⚠ **Neo4j 启动路径注意**：如果 Neo4j 安装路径含中文，直接执行 `bin\neo4j.bat console` 时 Java 会把路径转义成
> `\u5B66...` 形式的字面量，从而在 `D:\u5B66` 下**新建一个空库**（表现为连接成功但图谱数据为空）。
> 解决办法是先建立 ASCII 路径的目录联接，再从联接目录启动：
>
> ```cmd
> mklink /J D:\neo4j "<Neo4j 安装路径>"
> cd /d D:\neo4j\bin && neo4j.bat console
> ```
>
> 首次启动前需设置初始密码：`neo4j-admin.bat dbms set-initial-password <密码>`；
> 若数据为空，重新执行 `python scripts/import_to_neo4j.py` 导入即可（数据由 `data/imported/` 生成）。

### 2. 配置

复制 `.env.example` 为 `.env`，填写：

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=<你的 Neo4j 密码>
GLM_API_KEY=<你的模型 API Key>
GLM_BASE_URL=https://api.deepseek.com/v1
GLM_MODEL=deepseek-chat
```

`.env` 已在 `.gitignore` 中排除，**请勿提交真实密钥**。

> 健康风险评估模块的配置项（`ASSESSMENT_DB_PATH`、`ASSESSMENT_ENABLED`、`ASSESSMENT_MAX_TEXT_LENGTH`、
> `ASSESSMENT_SESSION_COOKIE`、`ASSESSMENT_SESSION_DAYS`）均为可选，不填即使用默认值，说明见 `.env.example`。

### 3. 构建数据与知识库

```bash
# 生成规范化导入数据（实体/关系/文本片段/别名）
python scripts/build_import_data.py

cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

python scripts/import_to_neo4j.py     # 导入图谱（需 Neo4j 已启动）
python scripts/build_vector_store.py  # 构建向量库
python scripts/test_retrieval.py      # 检索自检
python scripts/test_llm_connection.py # 模型连通性自检
```

### 4. 启动

```bash
# 后端（backend 目录）
python run.py                 # http://127.0.0.1:5000

# 前端（frontend 目录，另开一个终端）
npm install
npm run dev                   # http://localhost:5173
```

浏览器访问 `http://localhost:5173`，默认进入医学问答页。

## 接口一览

| 编号 | 方法 | 路径 | 说明 | 状态 |
|---|---|---|---|---|
| API-01 | POST | `/api/qa/ask` | 提交问题并返回回答、证据与来源 | 已实现 |
| API-02 | GET | `/api/qa/history` | 问答历史 | 暂未实现 |
| API-03 | GET | `/api/graph/overview` | 图谱概览统计 | 已实现 |
| API-04 | GET | `/api/graph/search` | 实体搜索（keyword、type） | 已实现 |
| API-05 | GET | `/api/graph/node/{id}` | 实体详情 | 已实现 |
| API-06 | GET | `/api/graph/neighbors/{id}` | 邻居节点与关系 | 已实现 |
| API-07 | POST | `/api/graph/path` | 两实体间关联路径 | 已实现 |
| API-08 | GET | `/api/evaluation/summary` | 实验总体统计 | 已实现（读取 `data/results/metrics.json`） |
| API-09 | GET | `/api/evaluation/compare` | 三方法指标对比 | 已实现（同上） |
| API-HA-01 | GET | `/api/health-assessment/diseases` | 评估项目列表 | 已实现 |
| API-HA-02 | GET | `/api/health-assessment/diseases/{id}` | 评估项目详情 | 已实现 |
| API-HA-03 | GET | `/api/health-assessment/session` | 匿名会话 | 已实现 |
| API-HA-04 | GET | `/api/health-assessment/questionnaires/{id}` | 获取问卷 | 已实现 |
| API-HA-05 | POST | `/api/health-assessment/start` | 创建评估记录 | 已实现 |
| API-HA-06 | POST | `/api/health-assessment/evaluate` | 规则评估 + 知识检索 | 已实现 |
| API-HA-07 | POST | `/api/health-assessment/symptoms/extract` | 自然语言症状抽取 | 已实现（LLM，可降级） |
| API-HA-08 | GET | `/api/health-assessment/report/{id}` | 评估报告（首次生成解释） | 已实现 |
| API-HA-09 | GET | `/api/health-assessment/history` | 历史评估记录 | 已实现 |
| API-HA-10 | DELETE | `/api/health-assessment/history/{id}` | 删除历史记录 | 已实现 |
| - | GET | `/api/health-assessment/health` | 评估模块自检 | 已实现 |
| - | GET | `/api/health` | 健康检查 | 已实现 |

所有接口统一返回：

```json
{ "success": true, "code": "SUCCESS", "message": "请求成功", "data": {}, "traceId": "..." }
```

## 对照实验与评价

测试集（50 题，覆盖疾病知识 / 症状关联 / 药品信息 / 检查信息 / 跨实体关系 / 超范围拒答）。
评分规则文件在实验运行结束后、首轮评分开始前完成最后一次写入；由于缺少可验证的运行前版本快照，
无法确认实验运行期间该文件的具体内容。流程如下：

```bash
cd backend
python scripts/run_evaluation.py        # 50 题 × 3 方式 = 150 次调用，保存原始输出
python scripts/build_scoring_sheet.py   # 生成评分表（自动预填要点命中、引用有效性、可疑断言）
python scripts/apply_scores.py          # 合并 AI 初评 → scoring_sheet_scored.csv
python scripts/build_review_xlsx.py     # 生成人工复核表 data/results/review_sheet.xlsx
# —— 在 Excel 中复核并保存（加 --prefill 可先按 AI 初评回填，仍需人工核对）——
python scripts/import_review.py --source "人工复核（作者）"   # 复核结果写回 scoring_sheet.csv
python scripts/aggregate_metrics.py     # 汇总为 data/results/metrics.json
python scripts/statistical_tests.py     # 配对 McNemar 检验 + 准确率 95% 置信区间
python scripts/run_ablation.py          # 消融实验（去图谱事实 / 别名扩展 / 去意图过滤）
python scripts/score_ablation.py && python scripts/aggregate_ablation.py  # 消融评分与汇总
python scripts/run_citation_eval.py     # 引用可追溯性实验（图谱事实编号 + 末尾引用 + 系统句子对齐）
```

| 问答方式 | 回答准确率 | 幻觉率 | 忠实度 | 引用准确率 | 拒答合理率 | 平均耗时 |
|---|---:|---:|---:|---:|---:|---:|
| LLM 直答（对照） | 90.0% | 100.0% | — | — | 20.0% | 3481 ms |
| 普通 RAG | 73.3% | 0.0% | 100.0% | 100.0% | 100.0% | 1821 ms |
| GraphRAG 联合检索 | 98.9% | 0.0% | 100.0% | 94.4% | 100.0% | 1824 ms |

完整的测试集构成、评分细则、抽样规则、结果分析与局限说明见：

- `data/test/test_set.json`、`data/test/evaluation_rules.md`
- `docs/experiment_report.md`
- `data/results/`（原始输出、评分表、指标汇总）

> 注明：当前评分表由 AI 完成首轮初评（`score_source` 列标注），需作者复核确认后作为最终分数；
> 论文中应如实描述评价方式。

## 健康风险评估（新增模块）

**入口**：前端左侧菜单「健康风险评估」→ 评估首页 / 评估项目 / 评估记录；
或直接访问 `http://localhost:5173/#/health-assessment`。

**流程**：选择项目 → 阅读适用/不适用说明 → 填写症状（AI 抽取后逐条确认或修改）→
动态问卷（单选/多选/数值题，带条件显隐）→ 规则引擎定级 + 图谱与文本检索 → 九段式报告 →
历史记录（可查看、删除，删除需确认）。

**设计要点**：

- **规则引擎独立定级**：风险等级只由 `health_rule_engine` 计算，大模型只生成解释文字；
  报告中 `risk_level` 与模型文本分列存储，模型无法覆盖等级；
- **危险信号优先**：呕血/黑便、雷击样头痛、新发神经缺损、压榨样胸痛等命中后直接提升为
  「需立即就医」，报告页顶部单独红条展示；
- **复用既有知识底座**：图谱走 `GraphService`、文本走 `retrieval_service`、实体识别走
  `entity_matcher`（与 GraphRAG 问答共用同一份 271 条别名映射），不新建知识库；
- **证据缺失如实说明**：Neo4j / ChromaDB 任一不可用，报告标注「未检索到可用证据」，不编造引用；
- **匿名会话**：系统没有账号体系，记录按浏览器会话（HttpOnly Cookie）隔离，
  换浏览器或清 Cookie 后无法找回，页面与接口均写明该限制；
- **演示版问卷**：ID Migraine™、ISI、GerdQ 均为需授权量表，本项目只参考结构、题目自撰，
  `instrument.licenseStatus = demo_no_license`，分数不可与正式量表互相换算。

**已知缺口（如实呈现，未通过改数据补齐）**：现有图谱没有「失眠」疾病节点，文本库也没有失眠主题片段，
失眠评估的图谱证据来自症状反查（抑郁症、广泛性焦虑障碍、甲状腺功能亢进症），报告会明确标注。

**文档**：

- `docs/health_assessment_architecture.md`（架构与分层）
- `docs/api_health_assessment.md`（11 个接口与错误码）
- `docs/database_design.md`（SQLite 表结构）
- `docs/health_rules.md`（问卷、规则、危险信号与量表版权核验）
- `docs/test_report.md`（测试与回归报告）

**运行测试**：

```bash
# 后端（在 backend 目录），130 个用例
.venv\Scripts\python.exe -m unittest discover -s tests -t . -v

# 前端（在 frontend 目录）
npm run type:check
npm run build:dev
```

**演示数据（可选）**：

清空并重新生成 6 条评估记录（覆盖三个项目的低/中/高/重档位，报告一并生成）：

```bash
del backend\data\health_assessment.db
backend\.venv\Scripts\python.exe backend\scripts\seed_demo_assessments.py
```

若要让浏览器历史页看到这些记录，把 Cookie `ha_session` 设为脚本默认会话 ID：

```js
document.cookie = "ha_session=5e1c9d2f7a4b4c8e9f0a1b2c3d4e5f60; path=/";
```

（在页面控制台执行后刷新即可；换成自己的会话 ID 则运行脚本时加 `--session <ID>`。）

## 数据说明

当前知识图谱包含 **233 个实体**（疾病 40、症状 88、药品 60、检查 45）、**404 条关系**
（`HAS_SYMPTOM` / `REQUIRES_TEST` / `INDICATED_FOR` / `HAS_COMPLICATION`）、**160 条文本片段**与
**271 条中文别名映射**。

数据为**人工整理的中文精选种子数据集**：条目依据 MedlinePlus 健康主题与《默沙东诊疗手册（家庭版）》
的公开条目整理为中文摘要，**不是原文复制**，每条记录保留来源条目名称与链接，便于按名称回溯核验。
受各数据源许可约束，仓库不包含原始数据文件。

> 已知局限：当前规模用于课程演示与对照实验，不追求临床完整性；文本片段为按疾病组织的概要性摘要，
> 覆盖面与深度均有限。

健康评估产生的记录保存在本地 SQLite（`backend/data/health_assessment.db`，可用 `ASSESSMENT_DB_PATH` 覆盖），
已加入 `.gitignore`，公开仓库不含任何真实评估记录。

## 免责声明

本系统是医学知识学习与一般信息查询的原型工具，不是医疗器械或临床决策系统，回答不能替代医生诊断、
治疗建议或处方决定。健康风险评估的筛查等级只表示「是否建议进一步就医评估」，不代表患有或没有某种疾病，
其问卷与规则为演示版本、未经临床验证，不能替代医生面诊；系统不推荐处方药，也不给出个体化用药剂量。
涉及用药、剂量、禁忌或治疗方案时，请咨询专业医务人员。

## 许可与致谢

- 项目代码：MIT 许可（见 `LICENSE`），课程作业原型。
- 前端界面基于 [Geeker Admin](https://github.com/HalseySpicy/Geeker-Admin)（MIT）精简改造，
  原始版权声明见 `frontend/LICENSE`。
- 数据来源：MedlinePlus、默沙东诊疗手册（家庭版），仅以中文摘要形式引用，未再分发原始数据。



