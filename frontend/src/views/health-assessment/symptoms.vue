<template>
  <div class="assessment-symptoms">
    <el-card class="card" shadow="never">
      <template #header>
        <div class="card-header">
          <div class="title">
            <el-icon><EditPen /></el-icon>
            <span>第一步：描述你的症状</span>
          </div>
          <span class="sub">记录编号：{{ recordId }}</span>
        </div>
      </template>

      <el-alert type="info" :closable="false" show-icon class="tip" title="AI 只会帮你整理文字，不会替你判断病情">
        <template #default> 抽取结果必须由你逐条确认或修改后才会计入评估。系统不会把模型输出直接当成你的症状。 </template>
      </el-alert>

      <el-input
        v-model="rawText"
        type="textarea"
        :rows="4"
        :maxlength="maxTextLength"
        show-word-limit
        resize="none"
        placeholder="例如：最近两个月经常睡不着，躺下一个多小时才能入睡，白天很累，情绪也比较低落"
      />

      <div class="toolbar">
        <el-button type="primary" :loading="extracting" @click="extract">
          <el-icon><MagicStick /></el-icon>
          AI 整理为结构化症状
        </el-button>
        <span class="muted">也可以直接在下方手动添加症状</span>
      </div>

      <el-alert
        v-if="llmNotice"
        :type="llmStatus === 'ok' ? 'success' : 'warning'"
        :closable="false"
        show-icon
        class="tip"
        :title="llmStatus === 'ok' ? '已提取，请核对以下结果' : '已降级为关键词匹配，请手动补充'"
      >
        <template #default>
          <p v-for="note in llmNotice" :key="note">{{ note }}</p>
        </template>
      </el-alert>

      <div v-if="commonSymptoms.length" class="common">
        <span class="label">常见症状：</span>
        <el-tag v-for="item in commonSymptoms" :key="item.id" class="chip" effect="plain" @click="addCommon(item)">
          {{ item.name_zh }}
        </el-tag>
      </div>
    </el-card>

    <el-card class="card" shadow="never">
      <template #header>
        <div class="card-header">
          <div class="title">
            <el-icon><Checked /></el-icon>
            <span>第二步：确认结构化症状</span>
          </div>
          <div class="tools">
            <span class="muted">已确认 {{ confirmedCount }} / {{ symptoms.length }} 条</span>
            <el-button type="primary" link :disabled="!symptoms.length" @click="confirmAll">全部确认</el-button>
            <el-button type="primary" link @click="addEmpty">新增一条</el-button>
          </div>
        </div>
      </template>

      <el-alert type="info" :closable="false" show-icon class="tip" title="只有勾选「我确认」的症状才会提交到评估报告" />

      <el-empty v-if="!symptoms.length" description="还没有症状，可以直接开始问卷，或先在上方描述症状" :image-size="70" />

      <div v-for="(item, index) in symptoms" :key="index" class="symptom-item" :class="{ flash: index === flashIndex }">
        <div class="row">
          <el-input v-model="item.symptomName" class="name" placeholder="症状名称，例如 头痛" maxlength="30" />
          <el-tag v-if="item.graphEntityId" type="success" effect="plain" size="small"> 已匹配 {{ item.graphEntityId }} </el-tag>
          <el-tag v-else type="info" effect="plain" size="small">未匹配图谱实体</el-tag>
          <el-tag size="small" effect="plain" type="warning">{{ sourceLabel(item.extractionSource) }}</el-tag>
          <el-button type="danger" link class="remove" @click="symptoms.splice(index, 1)">
            <el-icon><Delete /></el-icon>
            删除
          </el-button>
        </div>

        <div class="row">
          <el-input v-model="item.duration" class="field" placeholder="持续时间，例如 2 个月" maxlength="30">
            <template #prepend>持续</template>
          </el-input>
          <el-input v-model="item.frequency" class="field" placeholder="发生频率，例如 每天" maxlength="30">
            <template #prepend>频率</template>
          </el-input>
          <el-select v-model="item.severity" class="field" placeholder="严重程度" clearable>
            <el-option label="轻度" value="轻度" />
            <el-option label="中度" value="中度" />
            <el-option label="重度" value="重度" />
          </el-select>
        </div>

        <el-checkbox v-model="item.confirmed" class="confirm"> 我确认这条症状与我的情况相符（未勾选的不会计入评估） </el-checkbox>
      </div>
    </el-card>

    <div class="footer-actions">
      <span class="muted"> 已确认 {{ confirmedCount }} 条症状{{ confirmedCount ? "" : "（也可以不填症状直接答题）" }} </span>
      <div>
        <el-button @click="router.push('/health-assessment')">退出评估</el-button>
        <el-button type="primary" :disabled="!recordId" @click="next">下一步：填写问卷</el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts" name="healthAssessmentSymptoms">
import { ElMessage, ElMessageBox } from "element-plus";
import { computed, nextTick, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { extractSymptomsApi, getDiseaseApi, type HealthAssessment } from "@/api/modules/healthAssessment";
import { getEntityDetailApi } from "@/api/modules/medgraphrag";
import { useAssessmentStore } from "@/stores/modules/assessment";

const route = useRoute();
const router = useRouter();
const store = useAssessmentStore();

const recordId = computed(() => String(route.params.recordId || store.recordId));
const rawText = ref(store.rawText);
const symptoms = ref<HealthAssessment.Symptom[]>([...store.symptoms]);
const commonSymptoms = ref<{ id: string; name_zh: string }[]>([]);
const extracting = ref(false);
const llmStatus = ref<"ok" | "degraded" | "unavailable" | "">("");
const llmNotice = ref<string[]>([]);
const maxTextLength = ref(600);
const flashIndex = ref(-1);

const confirmedCount = computed(() => symptoms.value.filter(item => item.confirmed && item.symptomName.trim()).length);

const sourceLabel = (source: string) => ({ llm: "AI 抽取", keyword: "关键词匹配", manual: "手动添加" })[source] ?? source;

const loadCommonSymptoms = async () => {
  const diseaseId = store.diseaseId || "";
  if (!diseaseId) return;
  try {
    const { data } = await getDiseaseApi(diseaseId);
    const ids = data.disease.graph.anchorSymptomIds.slice(0, 6);
    const details = await Promise.all(
      ids.map(async id => {
        try {
          const detail = await getEntityDetailApi(id);
          return detail.data;
        } catch {
          return null;
        }
      })
    );
    commonSymptoms.value = details
      .filter((item): item is NonNullable<typeof item> => Boolean(item))
      .map(item => ({ id: item.id, name_zh: item.name_zh }));
  } catch {
    commonSymptoms.value = [];
  }
};

const addCommon = (item: { id: string; name_zh: string }) => {
  if (symptoms.value.some(exist => exist.graphEntityId === item.id)) {
    ElMessage.info(`${item.name_zh} 已在列表中`);
    return;
  }
  symptoms.value.push({
    symptomName: item.name_zh,
    graphEntityId: item.id,
    duration: null,
    frequency: null,
    severity: null,
    extractionSource: "manual",
    confirmed: true
  });
  flash(symptoms.value.length - 1);
};

const flash = (index: number) => {
  flashIndex.value = index;
  nextTick(() => {
    const items = document.querySelectorAll(".symptom-item");
    items[index]?.scrollIntoView({ behavior: "smooth", block: "center" });
  });
  window.setTimeout(() => {
    if (flashIndex.value === index) flashIndex.value = -1;
  }, 1600);
};

const confirmAll = () => {
  let changed = 0;
  symptoms.value.forEach(item => {
    if (item.symptomName.trim() && !item.confirmed) {
      item.confirmed = true;
      changed += 1;
    }
  });
  ElMessage.success(changed ? `已确认 ${changed} 条症状` : "没有需要确认的症状");
};

const addEmpty = () => {
  symptoms.value.push({
    symptomName: "",
    graphEntityId: null,
    duration: null,
    frequency: null,
    severity: null,
    extractionSource: "manual",
    confirmed: false
  });
};

const extract = async () => {
  const text = rawText.value.trim();
  if (!text) {
    ElMessage.warning("请先描述你的症状");
    return;
  }
  extracting.value = true;
  llmNotice.value = [];
  try {
    const { data } = await extractSymptomsApi({ text, diseaseId: store.diseaseId || undefined });
    llmStatus.value = data.llmStatus;
    llmNotice.value = data.notes || [];
    maxTextLength.value = data.maxTextLength || maxTextLength.value;

    const existing = new Map(symptoms.value.filter(item => item.symptomName).map(item => [item.symptomName, item]));
    const merged: HealthAssessment.Symptom[] = data.symptoms.map(item => {
      const old = existing.get(item.symptomName);
      return {
        ...item,
        // 用户此前已确认过的同名症状，保留确认状态，避免重复确认
        confirmed: old ? old.confirmed : false,
        duration: item.duration ?? old?.duration ?? null,
        frequency: item.frequency ?? old?.frequency ?? null,
        severity: item.severity ?? old?.severity ?? null
      };
    });
    symptoms.value = merged;
    if (data.unmatched?.length) {
      ElMessage.warning(`有 ${data.unmatched.length} 个症状未能匹配知识图谱实体，已按原文保留`);
    }
  } catch (error) {
    ElMessage.error((error as Error).message || "症状提取失败，可手动填写");
  } finally {
    extracting.value = false;
  }
};

const next = async () => {
  if (!store.diseaseId) {
    ElMessage.warning("评估上下文已失效，请重新选择评估项目");
    router.push("/health-assessment/diseases");
    return;
  }

  const named = symptoms.value.filter(item => item.symptomName.trim());
  const unconfirmed = named.filter(item => !item.confirmed);
  if (unconfirmed.length) {
    try {
      await ElMessageBox.confirm(
        `有 ${unconfirmed.length} 条症状未勾选确认，提交时不会计入评估报告。是否继续？`,
        "还有未确认的症状",
        {
          type: "warning",
          confirmButtonText: "继续（不提交这些）",
          cancelButtonText: "返回确认"
        }
      );
    } catch {
      return;
    }
  }

  // 只提交用户确认过的症状，避免把 AI 抽取结果当成用户真实症状
  const confirmed = named.filter(item => item.confirmed).map(item => ({ ...item, symptomName: item.symptomName.trim() }));

  store.setSymptoms(confirmed, rawText.value);
  router.push(`/health-assessment/record/${recordId.value}/questionnaire`);
};

onMounted(() => {
  // 从「历史记录 → 继续评估」进入时，diseaseId 通过 query 带回
  if (!store.diseaseId) {
    const fallback = String(route.query.diseaseId || "");
    if (fallback) {
      store.setDraft({ recordId: recordId.value, diseaseId: fallback });
    }
  }
  if (!store.diseaseId) {
    ElMessage.warning("请先选择评估项目");
    router.replace("/health-assessment/diseases");
    return;
  }
  loadCommonSymptoms();
});
</script>

<style scoped lang="scss">
.assessment-symptoms {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card-header {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;

  .title {
    display: flex;
    gap: 6px;
    align-items: center;
    font-weight: 600;
  }

  .tools {
    display: flex;
    gap: 10px;
    align-items: center;
  }

  .sub {
    font-size: 12px;
    color: var(--el-text-color-secondary);
  }
}

.tip {
  margin-bottom: 12px;

  p {
    margin: 2px 0;
    font-size: 13px;
  }
}

.toolbar {
  display: flex;
  gap: 12px;
  align-items: center;
  margin: 12px 0;
}

.common {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-top: 8px;

  .label {
    font-size: 13px;
    color: var(--el-text-color-secondary);
  }

  .chip {
    cursor: pointer;
  }
}

.symptom-item {
  padding: 12px 8px;
  border-bottom: 1px dashed var(--el-border-color-light);
  border-radius: 6px;
  transition: background-color 0.3s ease;

  &.flash {
    background-color: var(--el-color-primary-light-9);
  }

  &:last-child {
    border-bottom: none;
  }
}

.row {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
  margin-bottom: 8px;
}

.name {
  width: 220px;
}

.field {
  width: 240px;
}

.remove {
  margin-left: auto;
}

.confirm {
  margin-top: 4px;
}

.footer-actions {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
}

.muted {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
