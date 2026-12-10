<template>
  <div class="assessment-disease">
    <el-skeleton v-if="loading" :rows="8" animated />
    <el-alert v-else-if="!disease" type="error" show-icon :closable="false" title="评估项目不存在或加载失败">
      <el-button type="primary" link @click="router.push('/health-assessment/diseases')">返回项目列表</el-button>
    </el-alert>

    <template v-else>
      <el-card class="card" shadow="never">
        <template #header>
          <div class="card-header">
            <div class="title">
              <el-icon><component :is="disease.icon || 'FirstAidKit'" /></el-icon>
              <span>{{ disease.name }}</span>
              <el-tag size="small" effect="plain" type="info">{{ disease.statusLabel }}</el-tag>
            </div>
            <div class="tags">
              <el-tag size="small" effect="plain">约 {{ disease.estimatedMinutes }} 分钟</el-tag>
              <el-tag size="small" effect="plain">
                共 {{ disease.questionCount ?? "—" }} 题
                <span v-if="disease.conditionalQuestionCount">（含 {{ disease.conditionalQuestionCount }} 道条件题）</span>
              </el-tag>
              <el-tag size="small" effect="plain" type="warning">问卷 {{ disease.questionnaireVersion }}</el-tag>
              <el-tag size="small" effect="plain" type="warning">规则 {{ disease.ruleVersion }}</el-tag>
            </div>
          </div>
        </template>

        <p class="summary">{{ disease.summary }}</p>

        <div class="graph-box">
          <el-icon><Share /></el-icon>
          <template v-if="disease.graph.diseaseName">
            <span>图谱关联：</span>
            <strong>{{ disease.graph.diseaseName }}</strong>
            <span>（{{ disease.graph.diseaseId }}）</span>
          </template>
          <template v-else>知识图谱中暂无该疾病节点</template>
          <p v-if="disease.graph.note" class="graph-note">{{ disease.graph.note }}</p>
        </div>

        <div class="actions">
          <el-button type="primary" size="large" :loading="starting" @click="start">开始评估</el-button>
          <el-button size="large" @click="router.push('/health-assessment/diseases')">返回项目列表</el-button>
        </div>
      </el-card>

      <el-row :gutter="12">
        <el-col :xs="24" :md="12">
          <el-card class="card" shadow="never">
            <template #header>
              <div class="card-header">
                <div class="title">
                  <el-icon><CircleCheck /></el-icon>
                  <span>适用人群</span>
                </div>
              </div>
            </template>
            <ul class="list ok">
              <li v-for="item in disease.audience.applicable" :key="item">{{ item }}</li>
            </ul>
          </el-card>
        </el-col>

        <el-col :xs="24" :md="12">
          <el-card class="card" shadow="never">
            <template #header>
              <div class="card-header">
                <div class="title">
                  <el-icon><CircleClose /></el-icon>
                  <span>不适用情况</span>
                </div>
              </div>
            </template>
            <ul class="list danger">
              <li v-for="item in disease.audience.notApplicable" :key="item">{{ item }}</li>
            </ul>
            <el-alert
              v-if="disease.notApplicableNote"
              type="error"
              :closable="false"
              show-icon
              class="hint"
              :title="disease.notApplicableNote"
            />
          </el-card>
        </el-col>
      </el-row>

      <el-card class="card" shadow="never">
        <template #header>
          <div class="card-header">
            <div class="title">
              <el-icon><Guide /></el-icon>
              <span>评估流程</span>
            </div>
          </div>
        </template>
        <el-steps :active="0" align-center finish-status="success">
          <el-step v-for="(item, index) in disease.flow" :key="index" :title="`第 ${index + 1} 步`" :description="item" />
        </el-steps>
      </el-card>

      <el-row :gutter="12">
        <el-col :xs="24" :md="12">
          <el-card class="card" shadow="never">
            <template #header>
              <div class="card-header">
                <div class="title">
                  <el-icon><WarningFilled /></el-icon>
                  <span>需要注意的危险信号</span>
                </div>
                <span class="sub">命中后将优先提示立即/尽快就医</span>
              </div>
            </template>
            <el-alert
              v-for="item in disease.redFlags"
              :key="item"
              type="error"
              :closable="false"
              show-icon
              class="flag"
              :title="item"
            />
          </el-card>
        </el-col>

        <el-col :xs="24" :md="12">
          <el-card class="card" shadow="never">
            <template #header>
              <div class="card-header">
                <div class="title">
                  <el-icon><InfoFilled /></el-icon>
                  <span>评估依据与注意事项</span>
                </div>
              </div>
            </template>

            <div class="instrument">
              <div class="label">问卷性质</div>
              <p>
                {{ disease.instrument.name }}（{{
                  disease.instrument.licenseStatus === "demo_no_license" ? "演示版，未获授权" : disease.instrument.licenseStatus
                }}）
              </p>
              <p class="muted">{{ disease.instrument.licenseNote }}</p>
              <p class="muted">结构参考：{{ disease.instrument.basedOn }}</p>
              <p class="muted">核验情况：{{ disease.instrument.verification }}</p>
            </div>

            <ul class="list">
              <li v-for="item in disease.notes" :key="item">{{ item }}</li>
            </ul>

            <div class="sources">
              <div class="label">医学来源</div>
              <div v-for="(source, index) in disease.sources" :key="source.url || source.name || index" class="source">
                <el-link type="primary" :href="source.url ?? undefined" target="_blank" rel="noopener">
                  {{ source.name }}
                </el-link>
                <span v-if="source.note" class="muted">（{{ source.note }}）</span>
              </div>
            </div>
          </el-card>
        </el-col>
      </el-row>

      <el-alert type="warning" :closable="false" show-icon :title="disclaimer">
        <template #default>
          <p>筛查结果只表示「是否建议进一步就医评估」，不代表患有或没有某种疾病。</p>
          <p>问卷与规则均为演示版本，未经临床验证；不推荐处方药，也不给出个体化用药剂量。</p>
        </template>
      </el-alert>
    </template>
  </div>
</template>

<script setup lang="ts" name="healthAssessmentDisease">
import { ElMessage } from "element-plus";
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { getDiseaseApi, startAssessmentApi, type HealthAssessment } from "@/api/modules/healthAssessment";
import { useAssessmentStore } from "@/stores/modules/assessment";

const route = useRoute();
const router = useRouter();
const store = useAssessmentStore();

const disease = ref<HealthAssessment.Disease | null>(null);
const disclaimer = ref("");
const loading = ref(true);
const starting = ref(false);

const diseaseId = String(route.params.diseaseId || "");

const load = async () => {
  loading.value = true;
  try {
    const { data } = await getDiseaseApi(diseaseId);
    disease.value = data.disease;
    disclaimer.value = data.disclaimer;
  } catch (error) {
    ElMessage.error((error as Error).message || "评估项目加载失败");
    disease.value = null;
  } finally {
    loading.value = false;
  }
};

const start = async () => {
  if (!disease.value) return;
  starting.value = true;
  try {
    const { data } = await startAssessmentApi({ diseaseId: disease.value.id });
    store.setDraft({
      recordId: data.recordId,
      diseaseId: disease.value.id,
      diseaseName: disease.value.name
    });
    router.push(`/health-assessment/record/${data.recordId}/symptoms`);
  } catch (error) {
    ElMessage.error((error as Error).message || "创建评估记录失败，请确认后端服务已启动");
  } finally {
    starting.value = false;
  }
};

onMounted(load);
</script>

<style scoped lang="scss">
.assessment-disease {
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
    gap: 8px;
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

.summary {
  margin: 0 0 12px;
  line-height: 1.7;
  color: var(--el-text-color-regular);
}

.graph-box {
  padding: 10px 12px;
  margin-bottom: 12px;
  font-size: 13px;
  background-color: var(--el-fill-color-light);
  border-radius: 4px;

  .graph-note {
    margin: 6px 0 0;
    color: var(--el-text-color-secondary);
    line-height: 1.6;
  }
}

.actions {
  display: flex;
  gap: 8px;
}

.list {
  padding-left: 18px;
  margin: 0;
  line-height: 1.9;
  color: var(--el-text-color-regular);

  &.ok li::marker {
    color: var(--el-color-success);
  }

  &.danger li::marker {
    color: var(--el-color-danger);
  }
}

.hint {
  margin-top: 10px;
}

.flag {
  margin-bottom: 6px;
}

.instrument {
  margin-bottom: 12px;

  p {
    margin: 4px 0;
    font-size: 13px;
    line-height: 1.6;
  }
}

.label {
  margin-bottom: 4px;
  font-weight: 600;
}

.muted {
  color: var(--el-text-color-secondary);
}

.sources {
  margin-top: 12px;
  font-size: 13px;

  .source {
    margin-bottom: 4px;
  }
}
</style>
