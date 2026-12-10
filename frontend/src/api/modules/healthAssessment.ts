import http from "@/api";

/**
 * 健康风险评估接口（新增模块）
 *
 * 路径与后端 app/api/health_assessment.py 保持一致，响应沿用统一结构
 * {success, code, message, data, traceId}，业务字段在 data 中。
 */
export namespace HealthAssessment {
  export type RiskLevel = "low" | "moderate" | "high" | "very_high" | "urgent";
  export type QuestionType = "single" | "multi" | "scale" | "number";
  export type ExtractionSource = "llm" | "keyword" | "manual";

  export interface Source {
    name: string | null;
    url: string | null;
    note?: string;
  }

  export interface Instrument {
    kind?: string;
    name: string;
    licenseStatus: string;
    licenseNote?: string;
    basedOn?: string;
    verification?: string;
  }

  export interface Disease {
    id: string;
    name: string;
    shortName: string;
    summary: string;
    status: "demo" | "verified";
    statusLabel: string;
    icon?: string;
    estimatedMinutes: number;
    questionnaireVersion: string;
    ruleVersion: string;
    updatedAt: string;
    graph: {
      diseaseId: string | null;
      diseaseName: string | null;
      anchorSymptomIds: string[];
      note?: string;
    };
    instrument: Instrument;
    audience: { applicable: string[]; notApplicable: string[] };
    notApplicableNote?: string;
    flow: string[];
    notes: string[];
    redFlags: string[];
    sources: Source[];
    questionnaireReady: boolean;
    rulesReady: boolean;
    questionCount: number | null;
    conditionalQuestionCount: number | null;
  }

  export interface DiseaseListResult {
    diseases: Disease[];
    total: number;
    schemaVersion: string;
    updatedAt: string;
    disclaimer: string;
  }

  export interface QuestionOption {
    value: string;
    label: string;
  }

  export interface Condition {
    question?: string;
    op?: string;
    value?: unknown;
    all?: Condition[];
    any?: Condition[];
    not?: Condition;
  }

  export interface Question {
    id: string;
    type: QuestionType;
    title: string;
    description?: string | null;
    required?: boolean;
    safety?: boolean;
    options?: QuestionOption[];
    min?: number;
    max?: number;
    labels?: string[];
    showIf?: Condition | null;
  }

  export interface LevelInfo {
    level: RiskLevel;
    label: string;
    min: number;
    max: number;
  }

  export interface Questionnaire {
    diseaseId: string;
    title: string;
    intro: string;
    version: string;
    status: "demo" | "verified";
    estimatedMinutes: number;
    instrument: Instrument;
    instrumentStatusLabel: string;
    questions: Question[];
    totalQuestions: number;
    visibleQuestions: number;
    /** 含 showIf 的条件题数量（按答题情况出现） */
    conditionalQuestions: number;
    levels: LevelInfo[];
    ruleVersion: string;
    disclaimer: string;
  }

  export interface Symptom {
    symptomName: string;
    graphEntityId: string | null;
    duration?: string | null;
    frequency?: string | null;
    severity?: string | null;
    extractionSource: ExtractionSource;
    confirmed: boolean;
    rawText?: string | null;
  }

  export interface ExtractionResult {
    symptoms: Symptom[];
    unmatched: string[];
    duration?: string | null;
    frequency?: string | null;
    severity?: string | null;
    source: "llm" | "keyword";
    llmStatus: "ok" | "degraded" | "unavailable";
    notes: string[];
    diseaseId?: string | null;
    maxTextLength?: number;
  }

  export interface StartResult {
    recordId: string;
    sessionId: string;
    sessionIsNew: boolean;
    diseaseId: string;
    status: string;
    questionnaireVersion: string;
    ruleVersion: string;
    createdAt: string;
  }

  export interface RuleHit {
    ruleCode: string;
    ruleName: string;
    points: number;
    source: string;
  }

  export interface RedFlag {
    code: string;
    description: string;
    advice?: string;
    urgency: "emergency" | "urgent";
    source?: string;
  }

  export interface RuleResult {
    diseaseId: string;
    status: "evaluated" | "incomplete" | "not_applicable";
    riskLevel: RiskLevel | null;
    levelLabel: string | null;
    summary: string | null;
    advice: string | null;
    score: number | null;
    maxScore: number | null;
    hits: RuleHit[];
    redFlags: RedFlag[];
    exclusions: { code: string; description: string; advice?: string }[];
    missingQuestions: string[];
    ruleVersion: string;
    questionnaireVersion: string;
    statusLabel: string | null;
    notice: string | null;
    disclaimer: string | null;
    sources: Source[];
    evaluatedAt: string;
  }

  export interface GraphFact {
    fact: string;
    relType: string;
    relLabel?: string;
    from?: string;
    to?: string;
    nodeType?: string;
    nodeId?: string;
  }

  export interface Knowledge {
    graph: {
      available: boolean;
      disease: { id: string; name_zh: string } | null;
      facts: GraphFact[];
      relatedDiseases: {
        id: string;
        name: string;
        viaSymptom: string;
        relation: string;
      }[];
      matchedSymptoms: { symptomName: string; entityId: string; matchedBy?: string }[];
      unmatchedSymptoms: string[];
      sources: Source[];
      note?: string | null;
    };
    text: {
      available: boolean;
      insufficient: boolean;
      query: string;
      threshold?: number;
      evidence: {
        chunkId: string;
        title: string | null;
        content: string;
        score: number;
        sourceName: string | null;
        sourceUrl: string | null;
      }[];
      sources: Source[];
    };
    coverage: { graphCovered: boolean; textCovered: boolean; notes: string[] };
    errors: { service: string; message: string }[];
    retrievedAt: string | null;
    dataBoundary?: string;
  }

  export interface EvaluateResult {
    recordId: string;
    status: "evaluated" | "not_applicable";
    riskLevel: RiskLevel | null;
    rule: RuleResult;
    knowledge: Knowledge;
    knowledgeAvailable: boolean;
    next: string;
  }

  export interface ReportSection {
    key: string;
    title: string;
    source: "system" | "user" | "rule" | "llm" | "graph+llm" | "rule+llm" | "evidence";
    content: string;
    items: string[];
    available: boolean;
  }

  export interface ReportResult {
    record: {
      id: string;
      assessmentType: string;
      status: string;
      questionnaireVersion: string;
      ruleVersion: string;
      age: number | null;
      sex: string | null;
      duration: string | null;
      createdAt: string;
      updatedAt: string;
    };
    disease?: { id: string; name: string; shortName: string; statusLabel: string };
    userInput: { age: number | null; sex: string | null; duration: string | null; symptoms: Symptom[] };
    answers: Record<string, unknown>;
    rule: RuleResult;
    knowledge: Knowledge;
    report: {
      version: string;
      llmStatus: "pending" | "ok" | "unavailable";
      llmError: string | null;
      sections: ReportSection[];
      generatedAt: string;
    };
    disclaimer: string | null;
  }

  export interface HistoryItem {
    recordId: string;
    assessmentType: string;
    diseaseName: string;
    shortName: string;
    status: string;
    riskLevel: RiskLevel | null;
    levelLabel: string | null;
    createdAt: string;
    updatedAt: string;
    questionnaireVersion: string;
    ruleVersion: string;
  }

  export interface HistoryResult {
    records: HistoryItem[];
    total: number;
    limit: number;
    offset: number;
    sessionId: string | null;
    limitations: string[];
  }
}

/** API-HA-01 评估项目列表 */
export const listDiseasesApi = () =>
  http.get<HealthAssessment.DiseaseListResult>("/health-assessment/diseases", undefined, { loading: false });

/** API-HA-02 评估项目详情 */
export const getDiseaseApi = (diseaseId: string) =>
  http.get<{ disease: HealthAssessment.Disease; disclaimer: string }>(`/health-assessment/diseases/${diseaseId}`, undefined, {
    loading: false
  });

/** API-HA-04 问卷 */
export const getQuestionnaireApi = (diseaseId: string) =>
  http.get<HealthAssessment.Questionnaire>(`/health-assessment/questionnaires/${diseaseId}`, undefined, {
    loading: false
  });

/** API-HA-05 创建评估记录 */
export const startAssessmentApi = (data: { diseaseId: string; age?: number; sex?: string; duration?: string }) =>
  http.post<HealthAssessment.StartResult>("/health-assessment/start", data, { loading: false });

/** API-HA-07 症状抽取（调用大模型，超时放宽） */
export const extractSymptomsApi = (data: { text: string; diseaseId?: string }) =>
  http.post<HealthAssessment.ExtractionResult>("/health-assessment/symptoms/extract", data, {
    timeout: 180000,
    loading: false
  });

/** API-HA-06 提交答案并执行规则评估 + 知识检索 */
export const evaluateApi = (data: {
  recordId: string;
  answers: Record<string, unknown>;
  symptoms?: HealthAssessment.Symptom[];
}) =>
  http.post<HealthAssessment.EvaluateResult>("/health-assessment/evaluate", data, {
    timeout: 240000,
    loading: false
  });

/** API-HA-08 报告（首次生成会调用模型，超时放宽） */
export const getReportApi = (recordId: string, regenerate = false) =>
  http.get<HealthAssessment.ReportResult>(
    `/health-assessment/report/${recordId}${regenerate ? "?regenerate=1" : ""}`,
    undefined,
    { timeout: 300000, loading: false }
  );

/** API-HA-09 历史记录 */
export const getHistoryApi = (params: { limit?: number; offset?: number } = {}) =>
  http.get<HealthAssessment.HistoryResult>("/health-assessment/history", params, { loading: false });

/** API-HA-10 删除历史记录 */
export const deleteHistoryApi = (recordId: string) =>
  http.delete<{ recordId: string; deleted: boolean }>(`/health-assessment/history/${recordId}`, undefined, {
    loading: false
  });
