<template>
  <div class="eval-page">
    <!-- 实验设置 -->
    <el-card class="card" shadow="never">
      <template #header>
        <div class="card-header">
          <div class="title">
            <el-icon><TrendCharts /></el-icon>
            <span>实验对比</span>
          </div>
          <div class="actions">
            <span class="sub">同一测试集、同一模型与提示词规则下，三种问答方式的指标对比</span>
            <el-button :loading="loading" @click="loadData">
              <el-icon><Refresh /></el-icon>
              刷新数据
            </el-button>
          </div>
        </div>
      </template>

      <el-descriptions :column="2" size="small" border>
        <el-descriptions-item label="测试集">
          {{ testSetLabel }}
        </el-descriptions-item>
        <el-descriptions-item label="对比方式">LLM 直答、普通 RAG、GraphRAG 联合检索</el-descriptions-item>
        <el-descriptions-item label="模型与参数">{{ modelLabel }}</el-descriptions-item>
        <el-descriptions-item label="检索参数">{{ retrievalLabel }}</el-descriptions-item>
        <el-descriptions-item label="运行时间">{{ timeLabel }}</el-descriptions-item>
        <el-descriptions-item label="评分记录">{{ scoringLabel }}</el-descriptions-item>
      </el-descriptions>
    </el-card>

    <!-- 未生成数据时的说明 -->
    <el-alert
      v-if="!hasData"
      class="card"
      type="info"
      show-icon
      :closable="false"
      title="实验数据尚未生成"
      :description="loadError || '请先运行 backend/scripts/run_evaluation.py、build_scoring_sheet.py 与 aggregate_metrics.py，生成 data/results/metrics.json 后本页自动展示对比结果。'"
    />

    <!-- 指标卡 -->
    <el-row :gutter="12">
      <el-col v-for="item in summaryCards" :key="item.label" :xs="12" :sm="8" :md="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-value" :style="{ color: item.color }">{{ item.value }}</div>
          <div class="stat-label">{{ item.label }}</div>
        </el-card>
      </el-col>
    </el-row>

    <template v-if="hasData">
      <!-- 对比表 -->
      <el-card class="card" shadow="never">
        <template #header>
          <div class="card-header">
            <div class="title">
              <el-icon><DataAnalysis /></el-icon>
              <span>指标对比</span>
            </div>
            <span class="sub">「—」表示该方式不适用该指标（如 LLM 直答无检索证据，不评价引用准确率）</span>
          </div>
        </template>
        <el-table :data="metricsTable" size="small" border stripe>
          <el-table-column prop="label" label="问答方式" min-width="160" />
          <el-table-column prop="accuracy" label="回答准确率" align="center" />
          <el-table-column prop="hallucinationRate" label="幻觉率" align="center" />
          <el-table-column prop="faithfulness" label="忠实度" align="center" />
          <el-table-column prop="citationAccuracy" label="引用准确率" align="center" />
          <el-table-column prop="refusalRate" label="拒答合理率" align="center" />
          <el-table-column prop="avgLatency" label="平均耗时" align="center" />
        </el-table>
        <div class="table-note">
          <el-icon><InfoFilled /></el-icon>
          评价口径：回答准确率与幻觉率对全部在库题目全量评价；忠实度、引用准确率按 20% 系统抽样（10 题）评价；
          拒答合理率针对 5 道超范围题目评价。幻觉率采用「证据与知识库均不支持的具体断言」严格口径，
          LLM 直答无检索证据，其证据外断言全部计入，不代表医学错误。详见
          <el-link type="primary" :underline="false" @click="openRules">data/test/evaluation_rules.md</el-link>。
        </div>
      </el-card>

      <!-- 图表 -->
      <el-card class="card" shadow="never">
        <template #header>
          <div class="card-header">
            <div class="title">
              <el-icon><Histogram /></el-icon>
              <span>指标柱状对比</span>
            </div>
            <span class="sub">按指标分组，比较三种问答方式的表现</span>
          </div>
        </template>
        <ECharts v-if="chartOption" :option="chartOption" :height="320" />
      </el-card>
    </template>

    <!-- 指标说明（无数据时也展示，便于论文写作与答辩说明） -->
    <el-card class="card" shadow="never">
      <template #header>
        <div class="card-header">
          <div class="title">
            <el-icon><Document /></el-icon>
            <span>评价指标说明</span>
          </div>
        </div>
      </template>
      <el-table :data="METRIC_DEFINITIONS" size="small" border>
        <el-table-column prop="name" label="指标" width="140" />
        <el-table-column prop="purpose" label="评价目的" min-width="220" />
        <el-table-column prop="method" label="评价方式" min-width="260" />
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts" name="evaluation">
import { computed, onMounted, ref } from "vue";
import { ElMessageBox } from "element-plus";

import { getEvaluationCompareApi, getEvaluationSummaryApi, MedGraphRAG } from "@/api/modules/medgraphrag";
import ECharts from "@/components/ECharts/index.vue";
import type { ECOption } from "@/components/ECharts/config";

const METRIC_DEFINITIONS = [
  { name: "回答准确率", purpose: "回答是否覆盖参考答案的关键要点且无冲突性错误", method: "按关键要点覆盖率打 0 / 0.5 / 1 分，对全部在库题目评价" },
  { name: "幻觉率", purpose: "是否出现证据与知识库均不支持的具体医学断言", method: "标记无依据的药物名、数值、剂量等确定性断言，全量评价" },
  { name: "忠实度", purpose: "回答是否忠实于本次检索证据", method: "抽样 20%（10 题）逐条核对关键陈述能否被证据支持" },
  { name: "引用准确率", purpose: "引用来源是否真实存在且支持对应内容", method: "抽样 20%（10 题）核对「依据：证据 k」是否有效" },
  { name: "拒答合理率", purpose: "证据不足时是否合理提示或拒答", method: "对 5 道超出知识库范围的题目逐题判定" }
];

const loading = ref(false);
const loadError = ref("");
const summary = ref<MedGraphRAG.EvaluationSummary | null>(null);
const metrics = ref<MedGraphRAG.MethodMetrics[]>([]);
const scoringSources = ref<string[]>([]);

const scoringLabel = computed(() => (scoringSources.value.length ? scoringSources.value.join("；") : "—"));

const hasData = computed(() => metrics.value.length > 0 && (summary.value?.finished ?? 0) > 0);

const percent = (value: number | null | undefined) => (value === null || value === undefined ? "—" : `${(value * 100).toFixed(1)}%`);

const testSetLabel = computed(() => {
  const ts = summary.value?.testSet;
  return ts?.questions ? `${ts.questions} 道题（版本 ${ts.version ?? "—"}）` : "50 道题（疾病知识 / 症状 / 药品 / 检查 / 跨实体 / 超范围）";
});

const modelLabel = computed(() => {
  const exp = summary.value?.experiment;
  if (!exp?.model) return "固定同一模型版本，temperature = 0.2，同一系统提示词";
  return `${exp.model}，temperature = ${exp.temperature ?? 0.2}，max_tokens = ${exp.max_tokens ?? 1024}`;
});

const retrievalLabel = computed(() => {
  const r = summary.value?.experiment?.retrieval;
  if (!r) return "RAG top_k = 5；GraphRAG 图谱邻居 + 文本 top_k = 4";
  return `RAG top_k = ${r.rag_top_k}；GraphRAG 文本 top_k = ${r.graph_top_k}；证据阈值 cos ≥ ${r.score_threshold}`;
});

const timeLabel = computed(() => {
  const exp = summary.value?.experiment;
  if (!exp?.started_at) return "—";
  const minutes = exp.elapsed_seconds ? (exp.elapsed_seconds / 60).toFixed(1) : null;
  return `${exp.started_at.replace("T", " ")}${minutes ? `（耗时 ${minutes} 分钟）` : ""}`;
});

const summaryCards = computed(() => {
  const total = summary.value?.total ?? 0;
  const finished = summary.value?.finished ?? 0;
  return [
    { label: "测试问题总数", value: total || "—", color: "#0ea5a4" },
    { label: "已完成调用", value: finished || "—", color: "#3b82f6" },
    { label: "对比问答方式", value: metrics.value.length || 3, color: "#f59e0b" },
    { label: "评价指标", value: 5, color: "#10b981" }
  ];
});

const metricsTable = computed(() =>
  metrics.value.map(item => ({
    label: item.label ?? item.method,
    accuracy: percent(item.accuracy),
    hallucinationRate: percent(item.hallucinationRate),
    faithfulness: percent(item.faithfulness),
    citationAccuracy: percent(item.citationAccuracy),
    refusalRate: percent(item.refusalRate),
    avgLatency: item.avgLatencyMs ? `${item.avgLatencyMs} ms` : "—"
  }))
);

const chartOption = computed<ECOption | null>(() => {
  if (!hasData.value) return null;
  const metricNames = ["回答准确率", "幻觉率", "忠实度", "引用准确率", "拒答合理率"];
  const keys: (keyof MedGraphRAG.MethodMetrics)[] = [
    "accuracy",
    "hallucinationRate",
    "faithfulness",
    "citationAccuracy",
    "refusalRate"
  ];
  return {
    color: ["#94a3b8", "#3b82f6", "#0ea5a4"],
    tooltip: { trigger: "axis", valueFormatter: (value: number) => (value === null ? "—" : percent(value)) },
    legend: { bottom: 0 },
    grid: { top: 24, right: 20, bottom: 48, left: 54 },
    xAxis: { type: "category", data: metricNames, axisTick: { show: false } },
    yAxis: { type: "value", max: 1, axisLabel: { formatter: (value: number) => `${Math.round(value * 100)}%` } },
    series: metrics.value.map(item => ({
      name: item.label ?? item.method,
      type: "bar" as const,
      barMaxWidth: 34,
      data: keys.map(k => (item[k] as number | null | undefined) ?? null)
    }))
  } as ECOption;
});

const openRules = async () => {
  await ElMessageBox.alert(
    "评价规则在运行实验前定稿：准确率按关键要点覆盖率 0/0.5/1 计分；幻觉按是否出现无证据支持的具体医学断言判定；" +
      "忠实度与引用准确率按系统抽样对 10 道题评价；拒答合理率针对 5 道超出知识库范围的题目评价。",
    "评价规则",
    { confirmButtonText: "知道了" }
  );
};

const loadData = async () => {
  loading.value = true;
  loadError.value = "";
  try {
    const [summaryRes, compareRes] = await Promise.all([getEvaluationSummaryApi(), getEvaluationCompareApi()]);
    summary.value = summaryRes.data;
    metrics.value = compareRes.data.metrics ?? [];
    scoringSources.value = compareRes.data.scoring?.sources ?? [];
  } catch (error) {
    summary.value = null;
    metrics.value = [];
    scoringSources.value = [];
    loadError.value = error instanceof Error ? `实验数据接口暂不可用：${error.message}` : "";
  } finally {
    loading.value = false;
  }
};

onMounted(loadData);
</script>

<style scoped lang="scss">
.eval-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  .card {
    border-radius: 8px;
  }
  .card-header {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
    .title {
      display: flex;
      gap: 6px;
      align-items: center;
      font-size: 15px;
      font-weight: 600;
    }
    .actions {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
    }
    .sub {
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }
  }
  .stat-card {
    border-radius: 8px;
    :deep(.el-card__body) {
      padding: 16px 12px;
      text-align: center;
    }
    .stat-value {
      font-size: 24px;
      font-weight: 700;
      line-height: 1.5;
    }
    .stat-label {
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }
  }
  .table-note {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    align-items: center;
    margin-top: 12px;
    font-size: 12px;
    line-height: 1.8;
    color: var(--el-text-color-secondary);
  }
}
</style>
