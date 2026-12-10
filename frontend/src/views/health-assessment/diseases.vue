<template>
  <div class="assessment-diseases">
    <el-card class="card" shadow="never">
      <template #header>
        <div class="card-header">
          <div class="title">
            <el-icon><List /></el-icon>
            <span>评估项目</span>
          </div>
          <div class="tools">
            <el-input v-model="keyword" class="search-input" placeholder="搜索评估项目，例如 偏头痛 / 失眠 / 反流" clearable>
              <template #prefix>
                <el-icon><Search /></el-icon>
              </template>
            </el-input>
            <el-button @click="load">刷新</el-button>
          </div>
        </div>
      </template>

      <el-alert type="warning" :closable="false" show-icon class="disclaimer" :title="disclaimer" />

      <el-table v-loading="loading" :data="filtered" class="table" empty-text="没有匹配的评估项目">
        <el-table-column label="评估项目" min-width="200">
          <template #default="{ row }">
            <div class="name-cell">
              <span class="name">{{ row.name }}</span>
              <el-tag size="small" effect="plain" type="info">{{ row.statusLabel }}</el-tag>
            </div>
            <div class="graph-note">
              <template v-if="row.graph.diseaseName">
                图谱实体：{{ row.graph.diseaseName }}（{{ row.graph.diseaseId }}）
              </template>
              <template v-else>知识图谱无对应疾病节点，仅提供症状相关证据</template>
            </div>
          </template>
        </el-table-column>

        <el-table-column prop="summary" label="简介" min-width="320" show-overflow-tooltip />

        <el-table-column label="题量 / 时长" width="140" align="center">
          <template #default="{ row }">
            <div>{{ row.questionCount ?? "—" }} 题</div>
            <div class="muted">约 {{ row.estimatedMinutes }} 分钟</div>
          </template>
        </el-table-column>

        <el-table-column label="版本" width="150" align="center">
          <template #default="{ row }">
            <div class="muted">问卷 {{ row.questionnaireVersion }}</div>
            <div class="muted">规则 {{ row.ruleVersion }}</div>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="180" fixed="right" align="center">
          <template #default="{ row }">
            <el-button type="primary" link @click="open(row)">查看介绍</el-button>
            <el-button type="primary" link @click="start(row)">开始评估</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts" name="healthAssessmentDiseases">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";

import { listDiseasesApi, type HealthAssessment } from "@/api/modules/healthAssessment";

const router = useRouter();

const keyword = ref("");
const diseases = ref<HealthAssessment.Disease[]>([]);
const disclaimer = ref("");
const loading = ref(false);

const filtered = computed(() => {
  const key = keyword.value.trim();
  if (!key) return diseases.value;
  return diseases.value.filter(item => [item.name, item.shortName, item.summary].some(text => text.includes(key)));
});

const load = async () => {
  loading.value = true;
  try {
    const { data } = await listDiseasesApi();
    diseases.value = data.diseases;
    disclaimer.value = data.disclaimer;
  } finally {
    loading.value = false;
  }
};

// el-table 的插槽行类型是 DefaultRow，这里按业务类型收窄
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const open = (row: any) => router.push({ path: `/health-assessment/disease/${row.id as string}`, query: { mode: "intro" } });

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const start = (row: any) => router.push(`/health-assessment/disease/${row.id as string}`);

onMounted(load);
</script>

<style scoped lang="scss">
.assessment-diseases {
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

  .tools {
    display: flex;
    gap: 8px;
    align-items: center;
  }
}

.search-input {
  width: 280px;
}

.disclaimer {
  margin-bottom: 12px;
}

.name-cell {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 4px;

  .name {
    font-weight: 600;
  }
}

.graph-note {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.muted {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
