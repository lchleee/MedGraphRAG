# 健康风险评估模块：测试报告

测试日期：2026-12-10（第一轮）；2026-12-10 晚修订（真实使用反馈修复，见第 8 节）
测试环境：Windows + CPython 3.13.17（`backend/.venv`）、Neo4j 5.26（本机 7687）、
ChromaDB 1.5.9（`backend/data/chroma`）、DeepSeek `deepseek-chat`、Node 18+ / Vite 6。

## 1. 总览

| 类别 | 结果 |
|---|---|
| 后端单元/接口测试 | **111 个用例全部通过**（`python -m unittest discover -s tests -t .`） |
| 前端类型检查 | `vue-tsc --noEmit --skipLibCheck` 0 错误 |
| 前端构建 | `vite build --mode development` 成功 |
| 前端代码规范 | `eslint` 新增文件 0 error / 0 warning |
| 真实服务联调 | 三个评估方向全部跑通（含真实 LLM、Neo4j、ChromaDB） |
| 既有功能回归 | 三种问答模式、图谱 6 个接口、实验 2 个接口全部正常 |
| 受保护成果完整性 | 16 个实验数据/规则/文档文件 SHA256 与开发前基线**完全一致** |

## 2. 后端测试分布

| 测试文件 | 用例数 | 覆盖内容 |
|---|---:|---|
| `test_config_loader.py` | 8 | 3 个项目加载、必填字段/版本/来源校验、图谱实体 ID 真实性、重复 ID 与非法配置报错 |
| `test_repository.py` | 9 | 建表、记录 CRUD、会话隔离、字段白名单、答案 upsert、症状替换、报告与规则快照、风险等级不被解释覆盖 |
| `test_questionnaire.py` | 14 | 三份问卷加载、题目 ID 唯一、showIf 显隐、全量题目下发（含条件题）、必答缺失、非法选项、多选/数值范围、隐藏题忽略、缺失题目的中文描述、公开视图不含计分 |
| `test_rule_engine.py` | 17 | 低/中/高分级、失眠满分与隐藏题、GERD 8 分边界、多规则同时命中、红旗短路、红旗提升、缺答案、不适用优先、非法答案、缺规则、版本字段、分级区间连续、无 LLM 依赖 |
| `test_entity_matcher.py` | 4 | 抽取后与 55 条冻结快照逐条一致、`qa_service` 封装一致、别名词典 271 条不变 |
| `test_knowledge_service.py` | 8 | 图谱事实/文本证据、症状反查、图谱不可用、文本不可用、低相似度标注不足、失眠无疾病节点、未匹配症状保留、未知项目报错 |
| `test_symptom_extraction.py` | 9 | 合法 JSON 映射实体、代码块 JSON、非法重试一次、连续非法降级、LLM 不可用降级、超长症状名拒绝、症状过多拒绝、空文本/超长文本 |
| `test_report_service.py` | 9 | 九段结构与顺序、等级不被改写、LLM 非法/异常标记不可用、缓存不重复调用、force 重生成、不适用不调模型、缺报告报错、证据缺失如实说明、红旗措辞 |
| `test_api_evaluate.py` | 7 | 评估成功落库、红旗 urgent、答案不完整、非法答案、记录不存在、跨会话拒绝、症状持久化 |
| `test_api_report_history.py` | 11 | 报告生成与缓存、未评估报错、跨会话拒绝、历史列表/空会话/分页校验、删除与重复删除、跨会话删除、症状抽取接口与参数校验 |
| `test_api_health_assessment.py` | 14 | 项目列表/详情/失眠缺口、404、Cookie 会话下发与复用、伪造 Cookie、问卷接口、创建记录与参数校验、模块自检、关闭开关、既有 `/api/health` 与 `/api/evaluation/summary` 回归 |

合计：**111 个用例，0 失败**。

## 3. 真实服务功能测试

### 3.1 偏头痛（数据库与图谱均覆盖）

| 步骤 | 结果 |
|---|---|
| `GET /diseases` | 3 个项目，`DIS-008` 映射正确 |
| `POST /symptoms/extract`（真实 LLM） | `llmStatus=ok`，4 条症状，3 条匹配实体（失眠/乏力/情绪低落），1 条未匹配（入睡困难）按原文保留 |
| `POST /evaluate` | `risk=high`，`score=11/12`，6 条规则命中 |
| 知识检索 | 图谱 25 条事实、文本 5 条证据、0 错误 |
| `GET /report/{id}` | `llmStatus=ok`，9 段齐全，耗时约 3 秒，等级与规则一致 |

### 3.2 胃食管反流（完整流程 + 删除）

| 步骤 | 结果 |
|---|---|
| 建记录 | `HAR-527c34db3059`，问卷/规则版本 `0.1.0-demo` |
| 症状抽取（真实 LLM） | 3 条：反酸 SYM-025、烧心 SYM-027、夜间呛醒（未匹配） |
| 问卷 | 可见 10 / 共 11（`gerd_med` 按条件显隐） |
| 评估 | `moderate`，`11/18`，6 条命中，图谱 12 条事实、文本 5 条证据 |
| 报告 | 9 段，`llmStatus=ok`，3 秒 |
| 历史 | `total=1`（会话隔离生效，看不到其他会话的记录） |
| 删除 | 成功，删除后 `total=0` |

### 3.3 失眠（知识库缺口验证）

| 检查项 | 结果 |
|---|---|
| 图谱疾病节点 | `null`（配置与页面均如实说明） |
| 反查相关疾病 | 3 条：甲状腺功能亢进症、抑郁症、广泛性焦虑障碍（经「失眠」） |
| 图谱事实 | 3 条，均为「疾病 —关联症状→ 失眠」 |
| 文本证据 | 2 条（抑郁/焦虑条目，相似度 0.76/0.74） |
| 报告说明 | 明确写出「现有知识图谱没有失眠疾病节点」「相关疾病不代表用户患有」 |

## 4. 异常与边界测试

| 场景 | 处理 | 验证方式 |
|---|---|---|
| LLM 不可用 / 超时 | 症状抽取降级为关键词匹配（`llmStatus=unavailable`）；报告标注「模型解释不可用」并回退规则结论 | 单测 mock `LLMError` |
| LLM 返回非法 JSON | 重试一次，仍失败则降级 / 标注不可用 | 单测 side_effect |
| Neo4j 连接失败 | `knowledge.graph.available=false` + `errors`，报告标注图谱缺失 | 单测 mock `GraphServiceError` |
| ChromaDB 检索失败 | `knowledge.text.available=false`，报告标注文本依据缺失 | 单测 mock `RetrievalServiceError` |
| 文本相似度不足 | `insufficient=true`，只保留最接近片段并提示勿作结论 | 单测 0.41 分片段 |
| 实体无法匹配 | 保留原文并计入 `unmatchedSymptoms` / `unmatched` | 单测 + 真实 LLM 联调 |
| 问卷不存在 | `QUESTIONNAIRE_NOT_FOUND` | 单测（临时目录） |
| 答案格式错误 | `RULE_ENGINE_ERROR`；缺失必答 → `INVALID_ANSWERS` 且列出题目 | 单测 + 接口 |
| 记录不存在 | `RECORD_NOT_FOUND` | 单测 |
| 非本会话访问/删除 | `FORBIDDEN` | 单测（第二个 test client） |
| 模块关闭 | `ASSESSMENT_DISABLED` | 单测（开关切换） |

## 5. 回归测试

| 检查项 | 结果 |
|---|---|
| `POST /api/qa/ask`（llm） | 成功，2.3 s，无证据（符合基线设计） |
| `POST /api/qa/ask`（rag） | 成功，1.1 s，5 条证据 / 2 个来源 |
| `POST /api/qa/ask`（graphrag） | 成功，1.5 s，9 条证据 / 7 个来源，实体识别为「高血压→DIS-001」 |
| `GET /api/graph/overview` | 233 节点 / 404 关系（与开发前一致） |
| `GET /api/graph/search`、`/node`、`/neighbors`、`POST /path` | 全部成功 |
| `GET /api/evaluation/summary`、`/compare` | 150 次调用、3 组指标正常返回 |
| `GET /api/health` | 正常 |
| 前端既有页面编译 | 问答 / 图谱 / 实验三个页面在 Vite 下均返回 200 |

**受保护成果哈希**（开发前基线 = 开发后，全部一致）：

```
052CD11D5738F60C data/test/test_set.json
3959570A0FE9B51A data/test/evaluation_rules.md
7D0D6BDB35620DF8 data/results/metrics.json
6A8546351DC8E473 data/results/raw_outputs.jsonl
EFAD0058B229B78D data/results/scoring_sheet.csv
E7D7E2A229BBDD41 data/results/scoring_sheet_scored.csv
517AE799021254E6 data/results/scores_first_pass.json
D901AD1C8F8C852E data/results/review_sheet.xlsx
E678FD953BA6D3BA data/results/metrics.csv
FD78D46C9FBA15F2 data/results/manifest.json
14F223688133133F data/results/review_record.md
866211F48C8DF168 docs/experiment_report.md
06FEB9D7DC7DF443 data/imported/entities.json
37F036354FDC3779 data/imported/relations.json
47C050906542D7DE data/imported/aliases.json
5ADD72E65D18D255 data/imported/chunks.json
```

> 注：2026-12-10 对复核表述、评分来源字段与 `review_sheet.xlsx` 的状态提示做了文字修订；
> 上表哈希为修订前基线，实验输出、评分值与指标未变。

## 6. 如何复现

```bash
# 后端测试（在 backend 目录）
.venv\Scripts\python.exe -m unittest discover -s tests -t . -v

# 前端检查（在 frontend 目录）
npm run type:check
npx eslint --ext .ts,.vue src/views/health-assessment src/api/modules/healthAssessment.ts
npm run build:dev
```

## 7. 未覆盖的内容与局限

1. **无浏览器自动化测试**：前端以类型检查、构建、Vite 模块编译与人工接口联调验证，
   未做 Playwright 等端到端 UI 自动化（课程项目未引入该依赖）。
2. **未做临床验证**：规则阈值与问卷为演示版本，测试只验证「实现与配置一致」，
   不代表医学有效性。
3. **未做并发/压力测试**：SQLite + Flask 开发服务器，仅适合本地单人使用。
4. **失眠主题缺文本证据**：已如实标注，未通过修改知识库补齐（避免改动既有实验口径）。
5. **模型输出随机性**：报告解释文本每次生成可能不同，但风险等级、命中规则与证据由规则与检索固定。

## 8. 修订记录：真实使用反馈修复（2026-12-10 晚）

### 8.1 发现的 P0 缺陷

使用者按正常流程作答时，在"全部选完"后提交仍被拒绝。按后端访问日志还原操作路径
（15:22:53 建记录 → 15:24:07 症状抽取 → 15:24:31 拉问卷 → 15:25:40/44/57 连续三次提交失败），
并用接口原样复现：

```
GET /questionnaires/insomnia → questions=11（totalQuestions=12），不含 ins_notice
POST /evaluate（按看到的 11 题作答）→ success=false, code=INVALID_ANSWERS
message = 答案不完整，请补充：ins_notice
```

**根因**：`questionnaire_service.public_view()` 只返回「按空答案计算的可见题」，
条件题（`showIf`）不在返回体中；用户作答后前端无法渲染它，后端提交时却要求它。
偏头痛（`mig_duration`）、失眠（`ins_notice`）、反流（`gerd_med`）三个项目全部受影响。

**修复**：`questions` 改为返回全部题目，由前端按 `showIf` 实时显隐；新增
`conditionalQuestions` 字段用于提示「含 N 道条件题」。修复后实测：

| 项目 | 下发题数 | 含条件题 | 评估结果 |
|---|---:|---|---|
| 失眠 | 12/12 | `ins_notice` ✓ | `high`，15 分 |
| 偏头痛（有发作） | 13/13 | `mig_duration` ✓ | `high`，12/12 |
| 反流（有烧心） | 11/11 | `gerd_med` ✓ | `moderate`，8/18 |

### 8.2 同批修复的体验问题

| 编号 | 问题 | 处理 |
|---|---|---|
| P1-1 | 答题中刷新页面丢失答案 | 每次作答即写入 `sessionStorage` 草稿 |
| P1-2 | 报错暴露内部题号（`ins_notice`） | 后端改为「第 n 题 + 题干」，前端定位到该题并高亮 |
| P1-3 | 未勾选确认的症状也会提交，报告称"用户确认的症状" | 只提交已确认症状；未确认时弹窗提示不会计入 |
| P1-4 | 报告首次生成无进度提示 | 显示"正在生成模型解释（3–60 秒）"与已耗时 |
| P2-1 | 未完成的评估无法继续 | 历史记录对 `draft` 提供「继续评估」 |
| P2-2 | 逐题翻页、无法跳题、条件题导致"最后一题"漂移 | 改为单页问卷 + 题号导航 + 未答高亮 |
| P2-3 | 卡片写"13 题"但首屏只有 11 题 | 文案改为「共 13 题（含 2 道条件题）」 |
| P2-4 | 点选常见症状后无反馈 | 新增项自动滚动并高亮 |

### 8.3 修复后的复验

- 后端：`Ran 111 tests ... OK`（新增/调整 4 条断言，含"全量题目下发"与"错误信息不含内部 ID"）
- 前端：`vue-tsc` 0 错误、`eslint` 0 问题、`vite build` 成功
- 接口：三个项目的条件题路径均能正常完成评估（见 8.1 表）
- 受保护成果：16 个文件哈希仍与基线一致（第 5 节）

### 8.4 环境说明

开发期间 conda 基础环境被移除，`backend/.venv` 一度无法启动（`did not find executable`）。
已改用 CPython 3.13.17 并复用原 `site-packages`（237 个依赖包，无需重装），
在 `backend/.venv/pyvenv.cfg` 中记录新的解释器路径。此变更不影响项目代码与数据；
若在其他机器复现，请用 Python 3.13 重建 venv 并 `pip install -r requirements.txt`。

