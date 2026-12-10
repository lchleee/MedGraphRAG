# 健康风险评估模块：设计与架构说明

> 本文档描述 MedGraphRAG 新增的「健康风险评估（Health Assessment）」模块。
> 该模块为**增量开发**：不修改既有问答、图谱、实验三条业务链路的核心逻辑，
> 复用项目已有的 Neo4j 图谱、ChromaDB 向量检索与 LLM 调用服务。

## 1. 模块定位

| 项目 | 内容 |
|---|---|
| 模块名称 | 健康风险评估（Health Assessment） |
| 解决的问题 | 问答只能回答问题、无法系统收集症状；用户难以判断症状是否需要就医；纯大模型判断不可靠且不可溯源 |
| 输出 | 结构化筛查等级（规则引擎计算）+ 图谱与文本证据 + 模型解释（不改变等级） |
| 边界 | 只做健康风险筛查，不做诊断；不推荐处方药；不给个体化剂量 |
| 状态 | 课程演示原型，问卷与规则均为**演示版本**，未经临床验证 |

## 2. 分层与文件

```
backend/app/
├── api/
│   ├── __init__.py                 注册 5 个蓝图（新增 health_assessment）
│   └── health_assessment.py        健康评估 HTTP 接口（11 个）
├── services/
│   ├── entity_matcher.py           [新增] 别名匹配（从 qa_service 抽取，两处共用）
│   ├── qa_service.py               [改动] 别名匹配改为委托 entity_matcher（行为不变）
│   └── health/
│       ├── config_loader.py        评估项目配置加载与校验（按 mtime 缓存）
│       ├── questionnaire_service.py 问卷加载、条件显隐、答案校验
│       ├── conditions.py           条件表达式求值（问卷与规则共用）
│       ├── health_rule_engine.py   规则引擎（独立定级，不依赖 LLM）
│       ├── health_knowledge_service.py 图谱与文本证据检索（复用既有服务）
│       ├── symptom_extraction_service.py 自然语言→结构化症状（LLM + 降级）
│       ├── health_report_service.py 九段式报告组装 + 模型解释
│       ├── repository.py           SQLite 持久化（唯一写 SQL 的地方）
│       ├── session.py              匿名会话 Cookie
│       └── configs/
│           ├── diseases.json       3 个评估项目元数据
│           ├── questionnaires/     3 份演示问卷
│           ├── rules/              3 份规则配置
│           └── safety_flags.json   跨项目危险信号（红旗）
```

前端新增：

```
frontend/src/
├── api/modules/healthAssessment.ts      接口与类型
├── routers/modules/healthRouter.ts      7 条路由（不嵌套）
├── stores/modules/assessment.ts         单次评估草稿（sessionStorage）
└── views/health-assessment/
    ├── index.vue        评估首页（导航保留原有 3 个页面）
    ├── diseases.vue     评估项目列表
    ├── disease.vue      项目介绍（适用/不适用/流程/注意/来源）
    ├── symptoms.vue     症状填写与 AI 结果确认
    ├── questionnaire.vue 动态问卷（single/multi/scale/number）
    ├── report.vue       报告（分区视图 A–E + 九段全文）
    └── history.vue      历史记录（查看/删除，删除需确认）
```

## 3. 请求处理链路

```
前端
 │  GET  /diseases, /diseases/{id}            → config_loader（JSON 配置）
 │  POST /symptoms/extract                    → symptom_extraction_service → llm_client
 │  GET  /questionnaires/{id}                 → questionnaire_service（显隐/校验）
 │  POST /start                               → repository.create_record（draft）
 │  POST /evaluate                            → health_rule_engine（定级）
 │                                            → health_knowledge_service（Neo4j + Chroma）
 │                                            → repository（答案/症状/报告）
 │  GET  /report/{id}                         → health_report_service → llm_client（解释）
 │  GET  /history, DELETE /history/{id}        → repository
```

**关键约束**：`/evaluate` 不调用大模型，报告的解释文本由 `/report/{id}` 首次请求时生成并缓存。
这样规则结果与模型输出在时间、存储、接口三个层面都是分离的。

### 问卷下发策略（重要）

`GET /questionnaires/{id}` **返回全部题目**（含带 `showIf` 的条件题），由前端按作答实时显隐；
`visibleQuestions` 只表示「空答案时的初始可见数」，另用 `conditionalQuestions` 告知条件题数量。

只下发"当前可见题"会让条件题（偏头痛的持续时间、失眠的他人察觉、反流的自行服药）
永远无法出现，而规则引擎在提交时会要求这些必答题——这是开发中真实出现过的提交失败缺陷，
已在 `docs/test_report.md` 第 8 节记录，并用测试 `test_questionnaire.py` 守护。

## 4. 规则引擎（不依赖 LLM）
执行顺序固定为：

1. **输入完整性**：必答题目缺失 → `status=incomplete`，不做任何评分；
2. **适用人群与排除条件**：命中 → `status=not_applicable`，不评分；
3. **危险信号**（全局 `safety_flags.json` + 项目 `redFlags`）：
   - `emergency` → 等级直接为 `urgent`（需立即就医）；
   - `urgent` → 等级至少提升为 `high`；
4. **评分规则**：按配置逐条命中累加（固定分值或取答案数值）；
5. **分级**：按 `levels` 区间输出等级与建议。

输出骨架（前端、报告、数据库的共同契约）：

```json
{
  "status": "evaluated | incomplete | not_applicable",
  "riskLevel": "low | moderate | high | very_high | urgent",
  "levelLabel": "中",
  "score": 6,
  "maxScore": 12,
  "hits": [{ "ruleCode": "MIG-S2", "ruleName": "...", "points": 1, "source": "演示规则" }],
  "redFlags": [{ "code": "SAFE-RF-SUDDEN", "urgency": "emergency", "advice": "..." }],
  "exclusions": [],
  "ruleVersion": "0.1.0-demo",
  "questionnaireVersion": "0.1.0-demo"
}
```

引擎模块中不含 `llm_client` / `retrieval_service` / `graph_service` 的导入，
并有单元测试 `test_engine_has_no_llm_dependency` 守护该约束。

## 5. 知识复用（不重建知识库）

`health_knowledge_service.collect()`：

- **图谱**：`GraphService.node_detail` 取疾病节点，`GraphService.neighbors` 取直接关系；
  对无疾病节点的项目（失眠）用**首个锚点症状**做一次反查；
- **文本**：`retrieval_service.search()`，沿用问答链路的 `SCORE_THRESHOLD = 0.675`；
- **别名**：`entity_matcher`（与 GraphRAG 问答同一份别名映射，271 条）；
- 任何一侧失败都只记录 `errors` 并把 `available` 置为 `false`，**不编造证据**。

证据边界写进返回体：`dataBoundary` 明确「图谱关系与文本片段只表示知识库中的关联，
不能作为个人患病证据」。

## 6. 会话与持久化

- 无用户认证体系 → 匿名会话：首次请求下发 `ha_session`（uuid4，HttpOnly，30 天）；
- 记录按 `session_id` 隔离，查询与删除都校验归属（否则 `FORBIDDEN`）；
- 局限（接口 `limitations` 字段与页面同时展示）：换浏览器/清 Cookie 后无法找回；
  同一浏览器上其他人可见。

## 7. 安全设计要点

| 需求 | 实现 |
|---|---|
| 结果不等于诊断 | 所有响应与页面均带免责声明；等级文案为「建议进一步就医评估」 |
| 不让 LLM 定级 | 等级只来自规则引擎；报告提示词明确「不得修改等级」，`risk_level` 独立列存储 |
| 危险信号优先 | 引擎第 3 步短路提升等级；报告页顶部红条 + 接口 `redFlags` |
| 不编造来源 | 证据为空时报告写明「未检索到可用证据」；提示词禁止编造来源 |
| 不推荐处方药 | 提示词硬性要求；规则建议只到「到某专科就诊」层级 |
| 记录可追溯 | 记录保存 `questionnaire_version` / `rule_version`，规则同时快照入库 |

## 8. 已知局限

1. 知识图谱没有「失眠」疾病节点，文本库也没有失眠主题片段 → 失眠评估的图谱证据来自
   症状反查（抑郁症、广泛性焦虑障碍、甲状腺功能亢进症），报告会显式标注该缺口；
2. 三份问卷为自撰演示条目，**不是** ID Migraine™ / ISI / GerdQ，分数不可互相换算；
3. 阈值均为演示阈值，未经临床验证；
4. 首次检索会加载嵌入模型（约 10–40 秒），`/evaluate` 首次请求较慢；
5. 匿名会话不提供真实身份隔离，不能用于多用户部署。
