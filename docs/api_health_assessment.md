# 健康风险评估接口文档

- 统一前缀：`/api/health-assessment`
- 统一响应：`{success, code, message, data, traceId}`（HTTP 状态码恒为 200，业务成败看 `success`）
- 会话：首次调用 `GET /session`、`POST /start`、`POST /evaluate`、`GET /report/{id}` 时，
  服务端会下发 `ha_session`（HttpOnly Cookie）。也可通过请求头 `X-Assessment-Session` 显式携带。
- 医学免责：所有结果只表示「是否建议进一步就医评估」，不是诊断。

## 错误码

| code | 含义 | 典型场景 |
|---|---|---|
| `INVALID_PARAMS` | 参数缺失或格式错误 | 缺 `diseaseId`、`age` 非整数、`limit` 非数字 |
| `DISEASE_NOT_FOUND` | 评估项目不存在 | `diseases/sleep_apnea` |
| `QUESTIONNAIRE_NOT_FOUND` | 问卷未配置 | 新增项目但未放问卷 JSON |
| `CONFIG_ERROR` | 评估配置缺失/非法 | `diseases.json` 校验失败 |
| `REPOSITORY_ERROR` | 记录读写失败 | SQLite 不可用 |
| `RECORD_NOT_FOUND` | 评估记录不存在 | 删除/查看不存在的记录 |
| `FORBIDDEN` | 记录不属于当前匿名会话 | 换浏览器访问他人记录 |
| `INVALID_ANSWERS` | 必答题目缺失 | `message` 中给出「第 n 题 + 题干」 |
| `RULE_ENGINE_ERROR` | 答案非法或规则配置异常 | 选项值不在枚举内 |
| `REPORT_NOT_READY` | 尚未完成规则评估 | 对 `draft` 记录取报告 |
| `ASSESSMENT_DISABLED` | 模块被 `ASSESSMENT_ENABLED=false` 关闭 | — |

---

## 1. 获取评估项目列表

`GET /diseases`

```json
{
  "success": true, "code": "SUCCESS", "message": "请求成功",
  "data": {
    "diseases": [{
      "id": "migraine", "name": "偏头痛相关症状筛查", "shortName": "偏头痛",
      "summary": "…", "status": "demo", "statusLabel": "演示版问卷（未使用受版权量表原文）",
      "estimatedMinutes": 5,
      "questionnaireVersion": "0.1.0-demo", "ruleVersion": "0.1.0-demo",
      "graph": { "diseaseId": "DIS-008", "diseaseName": "偏头痛", "anchorSymptomIds": ["SYM-018"], "note": "…" },
      "instrument": { "name": "…", "licenseStatus": "demo_no_license", "licenseNote": "…", "basedOn": "…", "verification": "…" },
      "audience": { "applicable": ["…"], "notApplicable": ["…"] },
      "flow": ["…"], "notes": ["…"], "redFlags": ["…"], "sources": [{"name": "…", "url": "…"}],
      "questionnaireReady": true, "rulesReady": true, "questionCount": 13
    }],
    "total": 3, "schemaVersion": "0.1.0", "updatedAt": "2026-12-10", "disclaimer": "…"
  },
  "traceId": "…"
}
```

## 2. 获取评估项目详情

`GET /diseases/{disease_id}`

`data = {disease: <同上单个项目>, disclaimer}`；项目不存在返回 `DISEASE_NOT_FOUND`。

## 3. 症状提取

`POST /symptoms/extract`

```json
{ "text": "最近两个月经常睡不着，躺下一个多小时才能入睡，白天很累", "diseaseId": "insomnia" }
```

`text` 必填，长度上限 `ASSESSMENT_MAX_TEXT_LENGTH`（默认 600）。

响应 `data`：

```json
{
  "symptoms": [{
    "symptomName": "失眠", "graphEntityId": "SYM-070",
    "duration": "两个月", "frequency": null, "severity": null,
    "extractionSource": "llm", "confirmed": false, "rawText": null
  }],
  "unmatched": ["入睡困难"],
  "duration": "两个月", "frequency": null, "severity": null,
  "source": "llm", "llmStatus": "ok",
  "notes": ["以下症状未能在知识图谱中找到对应实体，将按原始文本保留：入睡困难"],
  "diseaseId": "insomnia", "maxTextLength": 600
}
```

- `llmStatus`：`ok` 正常；`degraded` 模型输出非法 JSON（已重试一次）→ 降级为关键词匹配；
  `unavailable` 模型不可用 → 同样降级。两种降级都会在 `notes` 中说明。
- **`confirmed` 恒为 `false`**：抽取结果必须由用户在页面上确认或修改后才能提交评估。

## 4. 获取问卷

`GET /questionnaires/{disease_id}`

```json
{
  "diseaseId": "migraine", "title": "…", "intro": "…", "version": "0.1.0-demo",
  "status": "demo", "estimatedMinutes": 5,
  "instrument": {"name": "…", "licenseStatus": "demo_no_license", "note": "…"},
  "instrumentStatusLabel": "演示版问卷（未使用受版权量表原文）",
  "questions": [{
    "id": "mig_nausea", "type": "single", "title": "头痛时是否恶心或想吐？",
    "required": true, "safety": false,
    "options": [{"value": "never", "label": "从不"}],
    "showIf": {"question": "mig_freq", "op": "ne", "value": "none"}
  }],
  "totalQuestions": 13,
  "visibleQuestions": 11,
  "conditionalQuestions": 2,
  "levels": [{"level": "low", "label": "低", "min": 0, "max": 3}],
  "ruleVersion": "0.1.0-demo", "disclaimer": "…"
}
```

> **`questions` 始终返回全部题目**（13 条），带 `showIf` 的条件题也在其中，由前端根据
> 用户作答实时显隐。`visibleQuestions` 表示「按空答案计算的初始可见题数」，
> `conditionalQuestions` 表示条件题数量。若只返回当前可见的题目，条件题（偏头痛的
> 持续时间、失眠的他人察觉、反流的自行服药）在答题过程中永远不会出现，而规则引擎
> 提交时又要求它们，会导致提交必然失败。

题目中**不含任何分值或阈值**（阈值只在规则配置中），避免前端或模型自行推断等级。

## 5. 创建评估记录

`POST /start`

```json
{ "diseaseId": "migraine", "age": 34, "sex": "female", "duration": "2 个月" }
```

`age` 可选（1–120 整数）、`sex`/`duration` 可选（≤20/≤100 字符）。响应：

```json
{ "recordId": "HAR-4e43bc86ac37", "sessionId": "…", "sessionIsNew": true,
  "diseaseId": "migraine", "status": "draft",
  "questionnaireVersion": "0.1.0-demo", "ruleVersion": "0.1.0-demo", "createdAt": "2026-12-10T15:00:00" }
```

## 6. 提交答案并执行规则评估

`POST /evaluate`（**不调用大模型**）

```json
{
  "recordId": "HAR-4e43bc86ac37",
  "answers": {"mig_age": "18-64", "mig_freq": "1-2", "mig_nausea": "sometimes"},
  "symptoms": [{"symptomName": "头痛", "graphEntityId": "SYM-018", "extractionSource": "llm", "confirmed": true}]
}
```

响应 `data`：

```json
{
  "recordId": "HAR-…",
  "status": "evaluated",
  "riskLevel": "moderate",
  "rule": { "…规则引擎完整输出，见 docs/health_rules.md…" },
  "knowledge": {
    "graph": {"available": true, "disease": {"id": "DIS-008", "name_zh": "偏头痛"}, "facts": [{"fact": "偏头痛 —关联症状→ 头痛（症状）"}],
               "relatedDiseases": [], "matchedSymptoms": [], "unmatchedSymptoms": [], "sources": [{"name": "MedlinePlus", "url": "…"}], "note": null},
    "text": {"available": true, "insufficient": false, "query": "…", "evidence": [{"chunkId": "CH-0030", "title": "偏头痛：常见症状", "content": "…", "score": 0.82, "sourceName": "…", "sourceUrl": "…"}], "sources": [], "threshold": 0.675},
    "coverage": {"graphCovered": true, "textCovered": true, "notes": []},
    "errors": [], "retrievedAt": "2026-12-10T15:00:05",
    "dataBoundary": "图谱关系与文本片段只表示知识库中的关联，不能作为个人患病证据。"
  },
  "knowledgeAvailable": true,
  "next": "/health-assessment/report/HAR-…"
}
```

- 必答缺失 → `INVALID_ANSWERS`，`message` 形如
  `还有 3 道必答题未完成：第 7 题「近 3 个月内，平均每月头痛发作几次？」、…`（不暴露内部题目 ID）；
- 人群不符 → `status = "not_applicable"`，`riskLevel = null`，不做知识检索；
- 知识检索失败不会让接口报错，而是 `knowledge.*.available = false` + `errors` 注明原因；
- `symptoms` 只应包含用户勾选确认过的条目（前端已过滤，未确认的不会提交）。

## 7. 获取评估报告

`GET /report/{record_id}`，可选 `?regenerate=1` 强制重新生成模型解释。

首次请求会调用模型生成第 4、5、7 段解释并缓存；之后直接读缓存。
**风险等级永远取自规则引擎**，模型文本不会写回 `riskLevel`。

```json
{
  "record": {"id": "HAR-…", "status": "reported", "questionnaireVersion": "0.1.0-demo", "ruleVersion": "0.1.0-demo", "createdAt": "…"},
  "disease": {"id": "migraine", "name": "偏头痛相关症状筛查", "shortName": "偏头痛", "statusLabel": "…"},
  "userInput": {"age": 34, "sex": null, "duration": "2 个月", "symptoms": [{"symptomName": "头痛", "graphEntityId": "SYM-018"}]},
  "answers": {"mig_freq": "1-2"},
  "rule": {"…": "规则引擎输出"},
  "knowledge": {"…": "同 /evaluate"},
  "report": {
    "version": "1.0.0-demo", "llmStatus": "ok", "llmError": null, "generatedAt": "…",
    "sections": [
      {"key": "overview", "title": "本次评估概况", "source": "system", "content": "…", "items": [], "available": true},
      {"key": "symptoms", "title": "用户症状汇总", "source": "user", "content": "…"},
      {"key": "ruleResult", "title": "规则筛查结果", "source": "rule", "content": "…", "items": ["…"]},
      {"key": "interpretation", "title": "结果解释", "source": "llm", "content": "…", "available": true},
      {"key": "knowledge", "title": "相关医学知识", "source": "graph+llm", "content": "…", "items": ["…"]},
      {"key": "sources", "title": "医学证据来源", "source": "evidence", "content": "…", "items": ["MedlinePlus 健康主题：Migraine"]},
      {"key": "advice", "title": "后续健康管理建议", "source": "rule+llm", "content": "…", "items": ["…"]},
      {"key": "visit", "title": "就医提示", "source": "rule", "content": "…"},
      {"key": "disclaimer", "title": "免责声明", "source": "system", "content": "…"}
    ]
  },
  "disclaimer": "…"
}
```

`llmStatus`：`ok` / `unavailable`（模型失败时报告仍完整，解释段标注不可用并回退到规则结论）/ `pending`（不适用人群，未调用模型）。

## 8. 历史记录

`GET /history?limit=20&offset=0`（`limit` 1–100）

```json
{
  "records": [{
    "recordId": "HAR-…", "assessmentType": "migraine", "diseaseName": "偏头痛相关症状筛查",
    "shortName": "偏头痛", "status": "reported", "riskLevel": "moderate", "levelLabel": "中",
    "createdAt": "…", "updatedAt": "…",
    "questionnaireVersion": "0.1.0-demo", "ruleVersion": "0.1.0-demo"
  }],
  "total": 1, "limit": 20, "offset": 0, "sessionId": "…",
  "limitations": ["系统没有用户账号体系，评估记录按浏览器匿名会话保存…"]
}
```

无会话时返回空列表（不报错）。

## 9. 删除历史记录

`DELETE /history/{record_id}`

```json
{ "recordId": "HAR-…", "deleted": true }
```

记录不存在 → `RECORD_NOT_FOUND`；不属于当前会话 → `FORBIDDEN`。删除会级联清除答案、症状与报告。

## 10. 匿名会话

`GET /session`

```json
{ "sessionId": "…", "isNew": true, "recordCount": 0, "expiresInDays": 30, "limitations": ["…"] }
```

## 11. 模块自检

`GET /health`

```json
{ "enabled": true, "diseaseCount": 3, "dbSchemaVersion": "1",
  "questionnairesReady": ["migraine", "insomnia", "gerd"],
  "rulesReady": ["migraine", "insomnia", "gerd"] }
```

## 附：与既有接口的关系

本模块**不修改**以下既有接口：`POST /api/qa/ask`、`GET /api/graph/*`、
`GET /api/evaluation/*`、`GET /api/health`。健康评估复用其底层服务
（`graph_service`、`retrieval_service`、`llm_client`、`entity_matcher`）。
