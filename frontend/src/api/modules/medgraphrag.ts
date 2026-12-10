import http from "@/api";

/**
 * MedGraphRAG 后端接口
 * 接口路径与需求说明书 7.2 节「核心接口清单」一致
 */
export namespace MedGraphRAG {
  /** 问答方式 */
  export type QaMethod = "llm" | "rag" | "graphrag";

  /** 证据条目（图谱事实与文本片段统一结构） */
  export interface Evidence {
    evidence_id?: string;
    type: "graph" | "text";
    chunk_id?: string;
    title?: string;
    content: string;
    source_name: string | null;
    source_url: string | null;
    score: number | null;
  }

  /** 句子级证据对齐结果 */
  export interface Sentence {
    index: number;
    text: string;
    evidence_ids: string[];
    status: "explicit" | "inferred" | "partial" | "none";
    score: number;
    invalid_ids?: string[];
  }

  export interface Source {
    name: string | null;
    url: string | null;
  }

  export interface AskParams {
    question: string;
    method: QaMethod;
  }

  export interface AskResult {
    answer: string;
    method: QaMethod;
    evidence: Evidence[];
    sources: Source[];
    matchedEntities?: string[];
    insufficientEvidence: boolean;
    sentences?: Sentence[];
    evidenceSupportRate?: number;
    evidenceCoverageRate?: number;
    citationScheme?: string;
  }

  /** 图谱实体 */
  export interface EntityNode {
    id: string;
    type: string;
    name_zh: string;
    name_en: string;
    desc: string | null;
    source_name: string | null;
    source_url: string | null;
  }

  export interface Overview {
    totalNodes: number;
    totalRelations: number;
    nodeCountsByType: Record<string, number>;
    relationCountsByType: Record<string, number>;
  }

  export interface Neighbor {
    node: EntityNode;
    relType: string;
    direction: "outgoing" | "incoming";
  }

  export interface NeighborsResult {
    source: EntityNode;
    neighbors: Neighbor[];
  }

  /** 实验指标（缺失指标为 null，例如 LLM 无检索证据时无引用准确率） */
  export interface MethodMetrics {
    method: string;
    label?: string;
    accuracy: number | null;
    hallucinationRate: number | null;
    faithfulness: number | null;
    citationAccuracy: number | null;
    refusalRate?: number | null;
    avgLatencyMs?: number | null;
    counts?: {
      inScope: number;
      outOfScope: number;
      sampled: number;
      faithfulnessScored: number;
      citationScored: number;
    };
  }

  export interface EvaluationSummary {
    total: number;
    finished: number;
    failed?: number;
    generatedAt?: string;
    testSet?: { version?: string; questions?: number; sha256?: string };
    experiment?: {
      model?: string;
      temperature?: number;
      max_tokens?: number;
      started_at?: string;
      finished_at?: string;
      elapsed_seconds?: number;
      calls?: number;
      retrieval?: { rag_top_k?: number; graph_top_k?: number; score_threshold?: number };
    };
    metrics: MethodMetrics[];
  }
}

/** API-01 提交医学问题 */
export const askQuestionApi = (data: MedGraphRAG.AskParams) =>
  http.post<MedGraphRAG.AskResult>("/qa/ask", data, { timeout: 120000, loading: false });

/** API-03 图谱概览 */
export const getGraphOverviewApi = () => http.get<MedGraphRAG.Overview>("/graph/overview", undefined, { loading: false });

/** API-04 实体搜索 */
export const searchEntityApi = (params: { keyword: string; type?: string }) =>
  http.get<{ results: MedGraphRAG.EntityNode[] }>("/graph/search", params, { loading: false });

/** API-05 实体详情 */
export const getEntityDetailApi = (id: string) => http.get<MedGraphRAG.EntityNode>(`/graph/node/${id}`, undefined, { loading: false });

/** API-06 邻居查询 */
export const getNeighborsApi = (id: string) =>
  http.get<MedGraphRAG.NeighborsResult>(`/graph/neighbors/${id}`, undefined, { loading: false });

/** API-08 实验总体统计（尚未实现时静默失败，由页面展示兜底说明） */
export const getEvaluationSummaryApi = () =>
  http.get<MedGraphRAG.EvaluationSummary>("/evaluation/summary", undefined, { loading: false, silent: true });

/** API-09 指标对比（尚未实现时静默失败，由页面展示兜底说明） */
export const getEvaluationCompareApi = () =>
  http.get<{
    metrics: MedGraphRAG.MethodMetrics[];
    generatedAt?: string;
    scoring?: { sampledQuestionIds?: string[]; sources?: string[]; rules?: string };
  }>("/evaluation/compare", undefined, { loading: false, silent: true });

/** 健康检查 */
export const getHealthApi = () =>
  http.get<Record<string, unknown>>("/health", undefined, { loading: false });
