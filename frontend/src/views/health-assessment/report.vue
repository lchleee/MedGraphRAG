<template>
  <div class="assessment-report">
    <el-card v-if="loading" class="card" shadow="never">
      <div class="loading-head">
        <el-icon class="is-loading"><Loading /></el-icon>
        <span>{{ loadingSeconds < 4 ? "正在加载评估结果…" : "正在生成模型解释，首次约需 3–60 秒…" }}</span>
        <span class="muted">{{ loadingSeconds }} s</span>
      </div>
      <el-skeleton :rows="8" animated />
    </el-card>
    <el-alert v-else-if="errorMessage" type="error" show-icon :closable="false" :title="errorMessage">
      <div class="error-actions">
        <el-button type="primary" link @click="load">重新加载</el-button>
        <el-button link @click="router.push('/health-assessment/history')">查看评估记录</el-button>
      </div>
    </el-alert>

    <template v-else-if="data && rule">
      <!-- 危险信号优先展示 -->
      <el-alert
        v-if="rule.riskLevel === 'urgent' || rule.redFlags.length"
        type="error"
        :closable="false"
        show-icon
        class="urgent"
        title="检测到需要优先就医的警示信号"
      >
        <template #default>
          <p v-for="flag in rule.redFlags" :key="flag.code" class="flag-line">
            <strong>{{ flag.description }}</strong>
            <span v-if="flag.advice">：{{ flag.advice }}</span>
          </p>
        </template>
      </el-alert>

      <el-card class="card" shadow="never">
        <template #header>
          <div class="card-header">
            <div class="title">
              <el-icon><Tickets /></el-icon>
              <span>健康风险评估报告</span>
            </div>
            <div class="tags">
              <el-tag size="small" effect="plain" type="info">{{ data.disease?.statusLabel }}</el-tag>
              <el-tag size="small" effect="plain">记录 {{ data.record.id }}</el-tag>
              <el-tag size="small" effect="plain">问卷 {{ data.record.questionnaireVersion }}</el-tag>
              <el-tag size="small" effect="plain">规则 {{ data.record.ruleVersion }}</el-tag>
            </div>
          </div>
        </template>

        <div class="risk-summary">
          <div class="level" :style="{ color: levelMeta.color }">
            <div class="level-label">{{ rule.levelLabel || levelMeta.label }}</div>
            <div class="level-sub">{{ riskTitle }}</div>
          </div>
          <div class="detail">
            <p class="line"><span class="muted">评估项目：</span>{{ data.disease?.name || rule.diseaseId }}</p>
            <p class="line"><span class="muted">评估时间：</span>{{ data.record.createdAt }}</p>
            <p class="line">
              <span class="muted">规则得分：</span>
              <template v-if="rule.score !== null"> {{ rule.score }} / {{ rule.maxScore }} </template>
              <template v-else>不适用，未评分</template>
            </p>
            <p v-if="rule.summary" class="line summary">{{ rule.summary }}</p>
            <el-progress
              v-if="rule.score !== null && rule.maxScore"
              :percentage="scorePercent"
              :color="levelMeta.color"
              :stroke-width="10"
            />
          </div>
        </div>

        <el-alert
          v-if="rule.status === 'not_applicable'"
          type="warning"
          :closable="false"
          show-icon
          class="tip"
          title="本次评估不适用"
          :description="rule.advice || '当前情况不适用本问卷，建议直接咨询医生。'"
        />
      </el-card>

      <el-tabs v-model="activeTab" class="tabs">
        <el-tab-pane label="分区视图（A–E）" name="parts">
          <!-- A 用户填写 -->
          <el-card class="card" shadow="never">
            <template #header>
              <div class="card-header">
                <div class="title">
                  <el-tag size="small" type="info" effect="dark">A</el-tag>
                  <span>我填写的信息</span>
                </div>
                <span class="sub">来自本人输入与确认，未经模型改写</span>
              </div>
            </template>

            <div class="kv">
              <span><span class="muted">年龄：</span>{{ data.userInput.age ?? "未填写" }}</span>
              <span><span class="muted">性别：</span>{{ data.userInput.sex ?? "未填写" }}</span>
              <span><span class="muted">症状持续时间：</span>{{ data.userInput.duration ?? "未填写" }}</span>
            </div>

            <div class="block">
              <div class="block-title">确认的症状</div>
              <el-table v-if="data.userInput.symptoms.length" :data="data.userInput.symptoms" size="small">
                <el-table-column prop="symptomName" label="症状" min-width="120" />
                <el-table-column label="图谱实体" width="120">
                  <template #default="{ row }">{{ row.graphEntityId ?? "未匹配" }}</template>
                </el-table-column>
                <el-table-column prop="duration" label="持续" width="120" />
                <el-table-column prop="frequency" label="频率" width="120" />
                <el-table-column prop="severity" label="程度" width="100" />
              </el-table>
              <el-empty v-else description="本次未填写结构化症状" :image-size="60" />
            </div>

            <div class="block">
              <div class="block-title">问卷答案</div>
              <el-table v-if="answerRows.length" :data="answerRows" size="small">
                <el-table-column prop="title" label="问题" min-width="280" />
                <el-table-column prop="answer" label="回答" min-width="140" />
              </el-table>
              <el-empty v-else description="没有可展示的答案" :image-size="60" />
            </div>
          </el-card>

          <!-- B 规则引擎 -->
          <el-card class="card" shadow="never">
            <template #header>
              <div class="card-header">
                <div class="title">
                  <el-tag size="small" type="success" effect="dark">B</el-tag>
                  <span>规则引擎计算的结果</span>
                </div>
                <span class="sub">等级由规则引擎产出，模型不能修改</span>
              </div>
            </template>

            <el-table v-if="rule.hits.length" :data="rule.hits" size="small">
              <el-table-column prop="ruleCode" label="规则编号" width="120" />
              <el-table-column prop="ruleName" label="命中条目" min-width="260" />
              <el-table-column label="分值" width="80" align="center">
                <template #default="{ row }">+{{ row.points }}</template>
              </el-table-column>
              <el-table-column prop="source" label="来源" width="120" />
            </el-table>
            <el-empty v-else description="没有命中任何评分条目" :image-size="60" />

            <div v-if="rule.exclusions.length" class="block">
              <div class="block-title">排除条件</div>
              <el-alert
                v-for="item in rule.exclusions"
                :key="item.code"
                type="warning"
                :closable="false"
                show-icon
                class="flag"
                :title="item.description"
                :description="item.advice"
              />
            </div>
          </el-card>

          <!-- C 图谱 -->
          <el-card class="card" shadow="never">
            <template #header>
              <div class="card-header">
                <div class="title">
                  <el-tag size="small" type="warning" effect="dark">C</el-tag>
                  <span>知识图谱关联</span>
                </div>
                <el-tag size="small" :type="graph.available ? 'success' : 'danger'" effect="plain">
                  {{ graph.available ? "Neo4j 已返回" : "图谱不可用" }}
                </el-tag>
              </div>
            </template>

            <el-alert
              type="info"
              :closable="false"
              show-icon
              class="tip"
              title="以下关系只表示知识库中的关联，不代表你患有这些疾病"
            />

            <div v-if="graph.disease" class="block">
              <div class="block-title">图谱中的疾病节点</div>
              <el-tag effect="plain" type="success">{{ graph.disease.name_zh }}（{{ graph.disease.id }}）</el-tag>
            </div>

            <div class="block">
              <div class="block-title">结构化关系（{{ graph.facts.length }} 条）</div>
              <ul v-if="graph.facts.length" class="fact-list">
                <li v-for="(item, index) in graph.facts" :key="index">{{ item.fact }}</li>
              </ul>
              <el-empty v-else description="未检索到结构化关系" :image-size="60" />
            </div>

            <div v-if="graph.relatedDiseases.length" class="block">
              <div class="block-title">症状反查到的相关疾病</div>
              <div class="chips">
                <el-tag v-for="item in graph.relatedDiseases" :key="item.id + item.viaSymptom" effect="plain" type="info">
                  {{ item.name }}（经「{{ item.viaSymptom }}」）
                </el-tag>
              </div>
            </div>

            <div v-if="graph.unmatchedSymptoms.length" class="block">
              <div class="block-title">未匹配到图谱实体的症状</div>
              <div class="chips">
                <el-tag v-for="item in graph.unmatchedSymptoms" :key="item" type="info" effect="plain">{{ item }}</el-tag>
              </div>
            </div>

            <el-alert v-for="note in graphNotes" :key="note" type="info" :closable="false" class="flag" :title="note" />
          </el-card>

          <!-- D 文本证据 -->
          <el-card class="card" shadow="never">
            <template #header>
              <div class="card-header">
                <div class="title">
                  <el-tag size="small" effect="dark">D</el-tag>
                  <span>医学文本参考依据</span>
                </div>
                <el-tag size="small" :type="text.available ? 'success' : 'danger'" effect="plain">
                  {{ text.available ? "ChromaDB 已返回" : "向量检索不可用" }}
                </el-tag>
              </div>
            </template>

            <el-alert
              v-if="text.insufficient"
              type="warning"
              :closable="false"
              show-icon
              class="tip"
              title="检索到的文本证据相似度不足，以下仅展示最接近的片段，请勿作为结论依据"
            />

            <div v-if="text.evidence.length" class="evidence-list">
              <div v-for="item in text.evidence" :key="item.chunkId" class="evidence">
                <div class="evidence-head">
                  <span class="evidence-title">{{ item.title || item.chunkId }}</span>
                  <el-tag size="small" effect="plain" type="info">相似度 {{ item.score.toFixed(2) }}</el-tag>
                </div>
                <p class="evidence-content">{{ item.content }}</p>
                <div class="evidence-source">
                  <el-link v-if="item.sourceUrl" type="primary" :href="item.sourceUrl" target="_blank" rel="noopener">
                    {{ item.sourceName || "查看来源" }}
                  </el-link>
                  <span v-else class="muted">{{ item.sourceName || "来源未标注" }}</span>
                </div>
              </div>
            </div>
            <el-empty v-else description="未检索到可用的文本依据" :image-size="60" />

            <div v-if="coverageNotes.length" class="block">
              <div class="block-title">检索说明</div>
              <ul class="note-list">
                <li v-for="note in coverageNotes" :key="note">{{ note }}</li>
              </ul>
            </div>
          </el-card>

          <!-- E 模型解释 -->
          <el-card class="card" shadow="never">
            <template #header>
              <div class="card-header">
                <div class="title">
                  <el-tag size="small" type="warning" effect="dark">E</el-tag>
                  <span>模型生成的解释</span>
                </div>
                <el-tag size="small" :type="data.report.llmStatus === 'ok' ? 'success' : 'warning'" effect="plain">
                  {{ llmStatusLabel }}
                </el-tag>
              </div>
            </template>

            <el-alert
              v-if="data.report.llmStatus !== 'ok'"
              type="warning"
              :closable="false"
              show-icon
              class="tip"
              title="模型解释不可用，以下内容取自规则引擎结论"
              :description="data.report.llmError || ''"
            />

            <div v-for="section in llmSections" :key="section.key" class="section">
              <div class="block-title">{{ section.title }}</div>
              <p class="section-content">{{ section.content }}</p>
              <div v-if="section.items.length" class="chips">
                <el-tag v-for="(item, index) in section.items" :key="index" effect="plain" type="info" class="chip-item">
                  {{ item }}
                </el-tag>
              </div>
            </div>

            <el-alert type="info" :closable="false" show-icon class="tip" title="模型只解释规则结果，不能修改风险等级" />
          </el-card>
        </el-tab-pane>

        <el-tab-pane label="完整报告（九段）" name="sections">
          <el-card class="card" shadow="never">
            <template #header>
              <div class="card-header">
                <div class="title">
                  <el-icon><Document /></el-icon>
                  <span>结构化报告</span>
                </div>
                <span class="sub">生成时间：{{ data.report.generatedAt }}</span>
              </div>
            </template>

            <div v-for="section in data.report.sections" :key="section.key" class="report-section">
              <div class="section-title">
                <span class="index">{{ sectionIndex(section.key) }}</span>
                <span>{{ section.title }}</span>
                <el-tag size="small" effect="plain" :type="sourceMeta(section.source).type">
                  {{ sourceMeta(section.source).label }}
                </el-tag>
                <el-tag v-if="!section.available" size="small" type="info" effect="plain">内容不可用</el-tag>
              </div>
              <p class="section-content">{{ section.content }}</p>
              <ul v-if="section.items.length" class="note-list">
                <li v-for="(item, index) in section.items" :key="index">{{ item }}</li>
              </ul>
            </div>
          </el-card>
        </el-tab-pane>
      </el-tabs>

      <el-alert type="warning" :closable="false" show-icon :title="data.disclaimer || '本报告不是医学诊断。'">
        <template #default>
          <p>筛查等级由规则引擎计算，模型仅生成解释性文字；证据缺失处已如实标注。</p>
          <p>本系统为课程演示原型，问卷与规则均为演示版本，不能替代医生面诊，也不提供处方药或剂量建议。</p>
        </template>
      </el-alert>

      <div class="actions">
        <el-button :loading="regenerating" @click="regenerate">重新生成解释</el-button>
        <el-button @click="router.push('/health-assessment/history')">查看评估记录</el-button>
        <el-button type="primary" @click="router.push('/health-assessment')">返回评估首页</el-button>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts" name="healthAssessmentReport">
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { getQuestionnaireApi, getReportApi, type HealthAssessment } from "@/api/modules/healthAssessment";
import { formatAnswer, riskMeta, SOURCE_META } from "@/views/health-assessment/constants";

const route = useRoute();
const router = useRouter();

const data = ref<HealthAssessment.ReportResult | null>(null);
const questionnaire = ref<HealthAssessment.Questionnaire | null>(null);
const loading = ref(true);
const loadingSeconds = ref(0);
const regenerating = ref(false);
const errorMessage = ref("");
const activeTab = ref("parts");

let loadingTimer: number | undefined;
const startTimer = () => {
  loadingSeconds.value = 0;
  loadingTimer = window.setInterval(() => {
    loadingSeconds.value += 1;
  }, 1000);
};
const stopTimer = () => {
  if (loadingTimer) {
    window.clearInterval(loadingTimer);
    loadingTimer = undefined;
  }
};

const recordId = computed(() => String(route.params.recordId || ""));
const rule = computed(() => data.value?.rule ?? null);
const graph = computed(
  () =>
    data.value?.knowledge.graph ?? {
      available: false,
      disease: null,
      facts: [],
      relatedDiseases: [],
      matchedSymptoms: [],
      unmatchedSymptoms: [],
      sources: [],
      note: null
    }
);
const text = computed(
  () => data.value?.knowledge.text ?? { available: false, insufficient: true, query: "", evidence: [], sources: [] }
);
const levelMeta = computed(() => riskMeta(rule.value?.riskLevel ?? null));

const scorePercent = computed(() => {
  if (!rule.value?.score || !rule.value?.maxScore) return 0;
  return Math.round((rule.value.score / rule.value.maxScore) * 100);
});

const riskTitle = computed(() => {
  if (rule.value?.status === "not_applicable") return "不适用本问卷";
  return levelMeta.value.advice;
});

const llmStatusLabel = computed(() => {
  const status = data.value?.report.llmStatus;
  if (status === "ok") return "模型解释已生成";
  if (status === "unavailable") return "模型解释不可用";
  return "模型未调用";
});

const graphNotes = computed(() => {
  const list = [...(data.value?.knowledge.coverage.notes ?? [])];
  if (graph.value.note) list.unshift(graph.value.note);
  return list;
});

const coverageNotes = computed(() => data.value?.knowledge.coverage.notes ?? []);

const llmSections = computed(() => {
  const sections = data.value?.report.sections ?? [];
  return sections.filter(section => ["interpretation", "knowledge", "advice"].includes(section.key));
});

const answerRows = computed(() => {
  const answers = data.value?.answers ?? {};
  const questions = questionnaire.value?.questions ?? [];
  const rows = Object.entries(answers).map(([questionId, value]) => {
    const question = questions.find(item => item.id === questionId);
    return {
      title: question?.title ?? questionId,
      answer: question ? formatAnswer(question, value) : String(value)
    };
  });
  return rows;
});

const sourceMeta = (source: string) => SOURCE_META[source] ?? { label: source, type: "primary" as const };

const sectionIndex = (key: string) => {
  const order = ["overview", "symptoms", "ruleResult", "interpretation", "knowledge", "sources", "advice", "visit", "disclaimer"];
  const index = order.indexOf(key);
  return index >= 0 ? index + 1 : "";
};

const load = async () => {
  loading.value = true;
  errorMessage.value = "";
  startTimer();
  try {
    const { data: result } = await getReportApi(recordId.value);
    data.value = result;
    getQuestionnaireApi(result.record.assessmentType)
      .then(response => {
        questionnaire.value = response.data;
      })
      .catch(() => {
        questionnaire.value = null;
      });
  } catch (error) {
    errorMessage.value = (error as Error).message || "报告加载失败";
  } finally {
    loading.value = false;
    stopTimer();
  }
};

const regenerate = async () => {
  try {
    await ElMessageBox.confirm("重新生成会再次调用大模型，可能需要 30–90 秒，风险等级不会被改变。", "重新生成解释", {
      type: "warning",
      confirmButtonText: "开始生成",
      cancelButtonText: "取消"
    });
  } catch {
    return;
  }
  regenerating.value = true;
  try {
    const { data: result } = await getReportApi(recordId.value, true);
    data.value = result;
    ElMessage.success("已重新生成解释");
  } catch (error) {
    ElMessage.error((error as Error).message || "重新生成失败");
  } finally {
    regenerating.value = false;
  }
};

onMounted(load);
onUnmounted(stopTimer);
</script>

<style scoped lang="scss">
.assessment-report {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.urgent {
  :deep(.el-alert__content) {
    line-height: 1.7;
  }

  .flag-line {
    margin: 2px 0;
  }
}

.loading-head {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--el-text-color-regular);
}

.card-header {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;

  .title {
    display: flex;
    gap: 6px;
    align-items: center;
    font-weight: 600;
  }

  .tags {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }

  .sub {
    font-size: 12px;
    color: var(--el-text-color-secondary);
  }
}

.risk-summary {
  display: flex;
  gap: 24px;
  align-items: center;
  padding-bottom: 8px;
  flex-wrap: wrap;

  .level {
    min-width: 140px;

    .level-label {
      font-size: 34px;
      font-weight: 700;
      line-height: 1.2;
    }

    .level-sub {
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }
  }

  .detail {
    flex: 1;
    min-width: 260px;
  }

  .line {
    margin: 4px 0;
    font-size: 14px;
  }

  .summary {
    color: var(--el-text-color-regular);
    line-height: 1.6;
  }
}

.muted {
  color: var(--el-text-color-secondary);
}

.tip {
  margin-bottom: 8px;
}

.tabs {
  :deep(.el-tabs__content) {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
}

.kv {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
  margin-bottom: 12px;
  font-size: 14px;
}

.block {
  margin-top: 16px;

  .block-title {
    margin-bottom: 8px;
    font-weight: 600;
  }
}

.fact-list {
  padding-left: 18px;
  margin: 0;
  line-height: 1.9;
  color: var(--el-text-color-regular);
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chip-item {
  height: auto;
  padding: 2px 8px;
  line-height: 1.6;
  white-space: normal;
}

.flag {
  margin-top: 6px;
}

.evidence-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.evidence {
  padding: 10px 12px;
  background-color: var(--el-fill-color-lighter);
  border-radius: 6px;

  .evidence-head {
    display: flex;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
  }

  .evidence-title {
    font-weight: 600;
  }

  .evidence-content {
    margin: 6px 0;
    font-size: 13px;
    line-height: 1.7;
    color: var(--el-text-color-regular);
  }

  .evidence-source {
    font-size: 12px;
  }
}

.note-list {
  padding-left: 18px;
  margin: 0;
  font-size: 13px;
  line-height: 1.8;
  color: var(--el-text-color-secondary);
}

.section {
  margin-bottom: 14px;
}

.section-content {
  margin: 0;
  line-height: 1.8;
  color: var(--el-text-color-regular);
  white-space: pre-wrap;
}

.report-section {
  padding: 12px 0;
  border-bottom: 1px dashed var(--el-border-color-light);

  &:last-child {
    border-bottom: none;
  }
}

.section-title {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 6px;
  font-weight: 600;

  .index {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 20px;
    height: 20px;
    font-size: 12px;
    color: #fff;
    background-color: var(--el-color-primary);
    border-radius: 50%;
  }
}

.actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}

.error-actions {
  display: flex;
  gap: 8px;
}
</style>
