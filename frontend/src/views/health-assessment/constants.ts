/**
 * 健康风险评估页面的展示常量与判定辅助
 *
 * 风险等级、字段来源的文案与颜色集中在这里，页面不再各自硬编码，
 * 也避免前端根据模型输出自行推断等级（等级只来自后端规则引擎）。
 */
import type { HealthAssessment } from "@/api/modules/healthAssessment";

export const RISK_META: Record<
  HealthAssessment.RiskLevel,
  { label: string; color: string; tag: "success" | "info" | "warning" | "danger"; advice: string }
> = {
  low: { label: "低", color: "#0ea5a4", tag: "success", advice: "风险较低，保持观察" },
  moderate: { label: "中", color: "#e6a23c", tag: "warning", advice: "建议关注并考虑就医" },
  high: { label: "较高", color: "#f56c6c", tag: "danger", advice: "建议尽快就医评估" },
  very_high: { label: "高", color: "#d32029", tag: "danger", advice: "建议尽快就医评估" },
  urgent: { label: "需立即就医", color: "#c00000", tag: "danger", advice: "请立即前往急诊或拨打 120" }
};

/** 报告字段来源标签：A 用户填写、B 规则、C 图谱、D 文本、E 模型 */
export const SOURCE_META: Record<string, { label: string; type: "primary" | "info" | "success" | "warning" | "danger" }> = {
  user: { label: "A 用户填写", type: "info" },
  rule: { label: "B 规则引擎", type: "success" },
  "graph+llm": { label: "C 图谱 + E 模型", type: "warning" },
  evidence: { label: "D 医学证据", type: "primary" },
  llm: { label: "E 模型解释", type: "warning" },
  "rule+llm": { label: "B 规则 + E 模型", type: "warning" },
  system: { label: "系统", type: "info" }
};

export const LEVEL_TYPE_LABEL: Record<string, string> = {
  Disease: "疾病",
  Symptom: "症状",
  Drug: "药品",
  Examination: "检查"
};

export function riskMeta(level: HealthAssessment.RiskLevel | null) {
  if (!level) return { label: "未评估", color: "#909399", tag: "info" as const, advice: "" };
  return RISK_META[level];
}

/** 评分等级（未命中危险信号时）→ Element Plus 标签类型 */
export function levelTagType(level: string | null) {
  return riskMeta(level as HealthAssessment.RiskLevel | null).tag;
}

/** 把问卷答案渲染成可读文本 */
export function formatAnswer(question: HealthAssessment.Question, value: unknown): string {
  if (value === null || value === undefined || value === "") return "未填写";
  if (Array.isArray(value)) {
    return value.map(item => question.options?.find(option => option.value === item)?.label ?? String(item)).join("、");
  }
  if (question.type === "scale" && typeof value === "number" && question.labels?.length) {
    return question.labels[value] ?? `${value} 分`;
  }
  if (question.type === "single") {
    return question.options?.find(option => option.value === value)?.label ?? String(value);
  }
  return String(value);
}
