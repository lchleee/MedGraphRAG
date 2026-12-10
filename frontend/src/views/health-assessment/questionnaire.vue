<template>
  <div class="assessment-questionnaire">
    <el-skeleton v-if="loading" :rows="8" animated />
    <el-alert v-else-if="errorMessage" type="error" show-icon :closable="false" :title="errorMessage">
      <el-button type="primary" link @click="load">重新加载</el-button>
    </el-alert>

    <template v-else-if="questionnaire">
      <el-card class="card" shadow="never">
        <template #header>
          <div class="card-header">
            <div class="title">
              <el-icon><DocumentChecked /></el-icon>
              <span>{{ questionnaire.title }}</span>
            </div>
            <div class="tags">
              <el-tag size="small" effect="plain" type="info">{{ questionnaire.instrumentStatusLabel }}</el-tag>
              <el-tag size="small" effect="plain">问卷 {{ questionnaire.version }}</el-tag>
              <el-tag size="small" effect="plain">规则 {{ questionnaire.ruleVersion }}</el-tag>
            </div>
          </div>
        </template>

        <p class="intro">{{ questionnaire.intro }}</p>

        <div class="progress-head">
          <span>
            已答 <strong>{{ answeredCount }}</strong> / {{ visibleQuestions.length }} 题
          </span>
          <span class="muted">
            共 {{ questionnaire.totalQuestions }} 题
            <span v-if="conditionalCount">（含 {{ conditionalCount }} 道条件题，按答题情况出现）</span>
          </span>
        </div>
        <el-progress :percentage="percentage" :stroke-width="8" :show-text="false" />

        <div class="jump-bar">
          <span class="label">题号：</span>
          <el-button
            v-for="(item, index) in visibleQuestions"
            :key="item.id"
            class="jump"
            :type="isAnswered(item) ? 'success' : 'default'"
            :plain="true"
            size="small"
            :class="{ missing: showMissing && isMissing(item) }"
            @click="scrollToQuestion(item.id)"
          >
            {{ index + 1 }}
          </el-button>
          <el-button
            v-if="showMissing && missingCount"
            type="danger"
            link
            class="jump-missing"
            @click="scrollToQuestion(firstMissingId)"
          >
            定位未答题（{{ missingCount }}）
          </el-button>
        </div>
      </el-card>

      <el-card class="card" shadow="never">
        <template v-for="(question, index) in visibleQuestions" :key="question.id">
          <div v-if="index === 0 && question.safety" class="group-title">安全筛查</div>
          <div v-if="index === firstMainIndex && firstMainIndex > 0" class="group-title">症状与影响</div>

          <div :id="anchorId(question.id)" class="q-block" :class="{ 'is-missing': showMissing && isMissing(question) }">
            <div class="q-title">
              <span class="idx">{{ index + 1 }}.</span>
              <span>{{ question.title }}</span>
              <span v-if="question.required" class="required">*</span>
              <el-tag v-if="question.safety" size="small" type="warning" effect="plain">安全筛查</el-tag>
            </div>
            <p v-if="question.description" class="desc">{{ question.description }}</p>

            <el-radio-group v-if="question.type === 'single'" v-model="answers[question.id]" class="options">
              <el-radio v-for="option in question.options" :key="option.value" :value="option.value" class="option">
                {{ option.label }}
              </el-radio>
            </el-radio-group>

            <el-checkbox-group v-else-if="question.type === 'multi'" v-model="answers[question.id]" class="options">
              <el-checkbox v-for="option in question.options" :key="option.value" :value="option.value" class="option">
                {{ option.label }}
              </el-checkbox>
            </el-checkbox-group>

            <el-radio-group v-else-if="question.type === 'scale'" v-model="answers[question.id]" class="options scale">
              <el-radio-button v-for="option in scaleOptions(question)" :key="option.value" :value="option.value">
                {{ option.label }}
              </el-radio-button>
            </el-radio-group>

            <el-input-number
              v-else-if="question.type === 'number'"
              v-model="answers[question.id]"
              :min="question.min"
              :max="question.max"
            />
          </div>
        </template>

        <el-empty v-if="!visibleQuestions.length" description="当前没有需要回答的题目" :image-size="70" />
      </el-card>

      <div class="footer-actions">
        <div class="hint">
          <span>{{ answeredCount }} / {{ visibleQuestions.length }} 题已答</span>
          <span v-if="showMissing && missingCount" class="warn"> 还有 {{ missingCount }} 道必答题未完成 </span>
        </div>
        <div class="buttons">
          <el-button @click="back">上一步</el-button>
          <el-button type="primary" :loading="submitting" @click="submit">
            {{ submitting ? "规则评估中…" : "提交评估" }}
          </el-button>
        </div>
      </div>

      <el-alert
        v-if="submitting"
        type="warning"
        :closable="false"
        show-icon
        class="submit-tip"
        title="正在执行规则评估与知识检索，首次检索需加载向量模型，可能需要 10–60 秒"
      />

      <el-alert type="warning" :closable="false" show-icon :title="questionnaire.disclaimer" />
    </template>
  </div>
</template>

<script setup lang="ts" name="healthAssessmentQuestionnaire">
import { ElMessage } from "element-plus";
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { evaluateApi, getQuestionnaireApi, type HealthAssessment } from "@/api/modules/healthAssessment";
import { useAssessmentStore } from "@/stores/modules/assessment";

const route = useRoute();
const router = useRouter();
const store = useAssessmentStore();

const questionnaire = ref<HealthAssessment.Questionnaire | null>(null);
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const answers = ref<Record<string, any>>({ ...store.answers });
const loading = ref(true);
const submitting = ref(false);
const errorMessage = ref("");
const showMissing = ref(false);

const recordId = computed(() => String(route.params.recordId || store.recordId));
const conditionalCount = computed(() => questionnaire.value?.conditionalQuestions ?? 0);

/** 与后端 conditions.py 等价的显隐判断（仅用于界面，最终以后端校验为准） */
const evalCondition = (condition: HealthAssessment.Condition, value: Record<string, unknown>): boolean => {
  if (!condition) return true;
  if (condition.all) return condition.all.every(item => evalCondition(item, value));
  if (condition.any) return condition.any.some(item => evalCondition(item, value));
  if (condition.not) return !evalCondition(condition.not, value);

  const questionId = condition.question;
  if (!questionId) return false;
  const answer = value[questionId];
  const answered = answer !== undefined && answer !== null && answer !== "";

  if (condition.op === "answered") return answered;
  if (condition.op === "unanswered") return !answered;
  if (!answered) return false;

  const expected = condition.value;
  switch (condition.op) {
    case "eq":
      return answer === expected;
    case "ne":
      return answer !== expected;
    case "in":
      return Array.isArray(expected) && expected.includes(answer);
    case "not_in":
      return Array.isArray(expected) && !expected.includes(answer);
    case "gt":
      return Number(answer) > Number(expected);
    case "gte":
      return Number(answer) >= Number(expected);
    case "lt":
      return Number(answer) < Number(expected);
    case "lte":
      return Number(answer) <= Number(expected);
    case "contains":
      return Array.isArray(answer) && answer.includes(expected);
    case "not_contains":
      return Array.isArray(answer) && !answer.includes(expected);
    default:
      return false;
  }
};

const visibleQuestions = computed<HealthAssessment.Question[]>(() => {
  if (!questionnaire.value) return [];
  return questionnaire.value.questions.filter(question =>
    question.showIf ? evalCondition(question.showIf, answers.value) : true
  );
});

const firstMainIndex = computed(() => visibleQuestions.value.findIndex(question => !question.safety));

const isAnswered = (question: HealthAssessment.Question) => {
  const value = answers.value[question.id];
  if (value === undefined || value === null || value === "") return false;
  if (Array.isArray(value)) return value.length > 0;
  return true;
};

const missingQuestions = computed(() => visibleQuestions.value.filter(question => question.required && !isAnswered(question)));
const missingCount = computed(() => missingQuestions.value.length);
const firstMissingId = computed(() => missingQuestions.value[0]?.id ?? "");
const answeredCount = computed(() => visibleQuestions.value.filter(isAnswered).length);
const percentage = computed(() =>
  visibleQuestions.value.length ? Math.round((answeredCount.value / visibleQuestions.value.length) * 100) : 0
);

const isMissing = (question: HealthAssessment.Question) => Boolean(question.required) && !isAnswered(question);

const scaleOptions = (question: HealthAssessment.Question) => {
  const min = question.min ?? 0;
  const max = question.max ?? (question.labels?.length ?? 1) - 1;
  return Array.from({ length: max - min + 1 }, (_, offset) => {
    const value = min + offset;
    return { value, label: question.labels?.[offset] ?? String(value) };
  });
};

const anchorId = (questionId: string) => `ha-question-${questionId}`;

const scrollToQuestion = (questionId: string) => {
  if (!questionId) return;
  nextTick(() => {
    document.getElementById(anchorId(questionId))?.scrollIntoView({ behavior: "smooth", block: "center" });
  });
};

const load = async () => {
  const diseaseId = store.diseaseId;
  if (!diseaseId) {
    ElMessage.warning("评估上下文已失效，请重新选择评估项目");
    router.replace("/health-assessment/diseases");
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  try {
    const { data } = await getQuestionnaireApi(diseaseId);
    questionnaire.value = data;
    // 多选题的 v-model 需要数组初值，避免 Element Plus 在 undefined 上告警
    data.questions.forEach(question => {
      if (question.type === "multi" && !Array.isArray(answers.value[question.id])) {
        answers.value[question.id] = [];
      }
    });
  } catch (error) {
    errorMessage.value = (error as Error).message || "问卷加载失败";
  } finally {
    loading.value = false;
  }
};

const back = () => router.push(`/health-assessment/record/${recordId.value}/symptoms`);

const submit = async () => {
  showMissing.value = true;

  if (missingCount.value) {
    scrollToQuestion(firstMissingId.value);
    ElMessage.warning(
      `还有 ${missingCount.value} 道必答题未完成，已定位到第 ${visibleQuestions.value.findIndex(item => item.id === firstMissingId.value) + 1} 题`
    );
    return;
  }

  submitting.value = true;
  try {
    const { data } = await evaluateApi({
      recordId: recordId.value,
      answers: answers.value,
      symptoms: store.symptoms.filter(item => item.confirmed && item.symptomName.trim())
    });
    store.setAnswers({ ...answers.value });
    if (data.status === "not_applicable") {
      ElMessage.warning("根据你的回答，本次评估不适用，报告会给出就医建议");
    }
    router.push(`/health-assessment/record/${recordId.value}/report`);
  } catch (error) {
    ElMessage.error((error as Error).message || "评估失败，请稍后重试");
  } finally {
    submitting.value = false;
  }
};

// 每次作答立即写入草稿，刷新页面不丢失
watch(
  answers,
  value => {
    store.setAnswers({ ...value });
  },
  { deep: true }
);

onMounted(load);
</script>

<style scoped lang="scss">
.assessment-questionnaire {
  display: flex;
  flex-direction: column;
  gap: 12px;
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
}

.intro {
  margin: 0 0 12px;
  color: var(--el-text-color-regular);
  line-height: 1.7;
}

.progress-head {
  display: flex;
  gap: 12px;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 6px;
  font-size: 13px;
}

.muted {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.jump-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  margin-top: 12px;

  .label {
    font-size: 12px;
    color: var(--el-text-color-secondary);
  }

  .jump {
    width: 32px;
    height: 28px;
    padding: 0;
  }

  .jump.missing {
    border-color: var(--el-color-danger);
    color: var(--el-color-danger);
  }

  .jump-missing {
    margin-left: 4px;
  }
}

.group-title {
  padding-bottom: 6px;
  margin: 16px 0 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-secondary);
  border-bottom: 1px solid var(--el-border-color-lighter);

  &:first-child {
    margin-top: 0;
  }
}

.q-block {
  padding: 14px;
  margin-bottom: 10px;
  background-color: var(--el-fill-color-lighter);
  border: 1px solid transparent;
  border-radius: 6px;
  scroll-margin-top: 80px;

  &.is-missing {
    background-color: var(--el-color-danger-light-9);
    border-color: var(--el-color-danger-light-5);
  }
}

.q-title {
  display: flex;
  gap: 6px;
  align-items: baseline;
  margin-bottom: 10px;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.6;

  .idx {
    color: var(--el-color-primary);
  }

  .required {
    color: var(--el-color-danger);
  }
}

.desc {
  margin: 0 0 10px;
  color: var(--el-text-color-secondary);
}

.options {
  display: flex;
  flex-direction: column;
  gap: 8px;

  &.scale {
    flex-direction: row;
    flex-wrap: wrap;
    gap: 8px;
  }
}

.option {
  height: auto;
}

.footer-actions {
  position: sticky;
  bottom: 0;
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  background-color: var(--el-bg-color);
  border-top: 1px solid var(--el-border-color-lighter);
  box-shadow: 0 -2px 8px rgb(0 0 0 / 4%);

  .hint {
    display: flex;
    gap: 12px;
    font-size: 13px;
  }

  .warn {
    font-weight: 600;
    color: var(--el-color-danger);
  }
}

.submit-tip {
  margin-top: 4px;
}
</style>
