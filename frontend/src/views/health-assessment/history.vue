<template>
  <div class="assessment-history">
    <el-card class="card" shadow="never">
      <template #header>
        <div class="card-header">
          <div class="title">
            <el-icon><Clock /></el-icon>
            <span>我的评估记录</span>
          </div>
          <div class="tools">
            <el-button :loading="loading" @click="load">刷新</el-button>
            <el-button type="primary" @click="router.push('/health-assessment/diseases')">新建评估</el-button>
          </div>
        </div>
      </template>

      <el-alert type="info" :closable="false" show-icon class="tip" title="记录按浏览器匿名会话保存">
        <template #default>
          <p v-for="item in limitations" :key="item">{{ item }}</p>
        </template>
      </el-alert>

      <el-table v-loading="loading" :data="records" class="table" empty-text="还没有评估记录">
        <el-table-column label="评估时间" width="180">
          <template #default="{ row }">{{ row.createdAt }}</template>
        </el-table-column>

        <el-table-column label="评估项目" min-width="220">
          <template #default="{ row }">
            <div class="name">{{ row.diseaseName || row.assessmentType }}</div>
            <div class="muted">{{ row.shortName }} · {{ row.assessmentType }}</div>
          </template>
        </el-table-column>

        <el-table-column label="筛查结果" width="160" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.riskLevel" :type="riskMeta(row.riskLevel).tag" effect="dark">
              {{ row.levelLabel || riskMeta(row.riskLevel).label }}
            </el-tag>
            <el-tag v-else type="info" effect="plain">未完成</el-tag>
          </template>
        </el-table-column>

        <el-table-column label="版本" width="150" align="center">
          <template #default="{ row }">
            <div class="muted">问卷 {{ row.questionnaireVersion }}</div>
            <div class="muted">规则 {{ row.ruleVersion }}</div>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="180" align="center" fixed="right">
          <template #default="{ row }">
            <el-button v-if="row.status === 'draft'" type="primary" link @click="resume(row)">继续评估</el-button>
            <el-button v-else type="primary" link @click="view(row)">查看报告</el-button>
            <el-button type="danger" link :loading="deleting === row.recordId" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[5, 10, 20]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="onSizeChange"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts" name="healthAssessmentHistory">
import { ElMessage, ElMessageBox } from "element-plus";
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";

import { deleteHistoryApi, getHistoryApi, type HealthAssessment } from "@/api/modules/healthAssessment";
import { riskMeta } from "@/views/health-assessment/constants";

const router = useRouter();

const records = ref<HealthAssessment.HistoryItem[]>([]);
const limitations = ref<string[]>([]);
const loading = ref(false);
const deleting = ref("");
const total = ref(0);
const page = ref(1);
const pageSize = ref(10);

const load = async () => {
  loading.value = true;
  try {
    const { data } = await getHistoryApi({
      limit: pageSize.value,
      offset: (page.value - 1) * pageSize.value
    });
    records.value = data.records;
    total.value = data.total;
    limitations.value = data.limitations;
  } catch (error) {
    ElMessage.error((error as Error).message || "历史记录加载失败");
  } finally {
    loading.value = false;
  }
};

const onSizeChange = () => {
  page.value = 1;
  load();
};

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const view = (row: any) => {
  router.push(`/health-assessment/record/${row.recordId as string}/report`);
};

// 未完成的记录可以继续填写：带上 diseaseId，症状页会据此恢复评估上下文
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const resume = (row: any) => {
  router.push(`/health-assessment/record/${row.recordId as string}/symptoms?diseaseId=${row.assessmentType as string}`);
};

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const remove = async (row: any) => {
  try {
    await ElMessageBox.confirm(`确定删除 ${row.createdAt} 的「${row.diseaseName}」评估记录吗？删除后无法恢复。`, "删除评估记录", {
      type: "warning",
      confirmButtonText: "删除",
      cancelButtonText: "取消",
      confirmButtonClass: "el-button--danger"
    });
  } catch {
    return;
  }

  deleting.value = row.recordId;
  try {
    await deleteHistoryApi(row.recordId);
    ElMessage.success("记录已删除");
    if (records.value.length === 1 && page.value > 1) page.value -= 1;
    await load();
  } catch (error) {
    ElMessage.error((error as Error).message || "删除失败");
  } finally {
    deleting.value = "";
  }
};

onMounted(load);
</script>

<style scoped lang="scss">
.assessment-history {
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
  }
}

.tip {
  margin-bottom: 12px;

  p {
    margin: 2px 0;
    font-size: 13px;
  }
}

.name {
  font-weight: 600;
}

.muted {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>
