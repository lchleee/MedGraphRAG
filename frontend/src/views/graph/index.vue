<template>
  <div class="graph-page">
    <!-- 概览统计 -->
    <el-row :gutter="12">
      <el-col v-for="item in statCards" :key="item.label" :xs="12" :sm="8" :md="4">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-value" :style="{ color: item.color }">{{ item.value }}</div>
          <div class="stat-label">{{ item.label }}</div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 搜索 -->
    <el-card class="card" shadow="never">
      <div class="search-bar">
        <el-input
          v-model="keyword"
          class="search-input"
          placeholder="搜索实体：中文名 / 英文名 / 中文别名，例如 高血压、心梗、二甲双胍"
          clearable
          @keyup.enter="search"
        >
          <template #prefix>
            <el-icon><Search /></el-icon>
          </template>
        </el-input>
        <el-select v-model="entityType" class="type-select" placeholder="全部类型" clearable>
          <el-option v-for="item in ENTITY_TYPES" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-button type="primary" :loading="searching" @click="search">搜索</el-button>
      </div>

      <div v-if="results.length" class="search-result">
        <span class="label">匹配到 {{ results.length }} 个实体：</span>
        <el-tag
          v-for="item in results"
          :key="item.id"
          :effect="current?.id === item.id ? 'dark' : 'plain'"
          :type="tagType(item.type)"
          class="result-tag"
          @click="selectEntity(item.id)"
        >
          {{ item.name_zh }} · {{ typeLabel(item.type) }}
        </el-tag>
      </div>
      <el-empty v-else-if="searched" description="没有匹配的实体，可尝试更换关键词或清空类型筛选" :image-size="60" />
    </el-card>

    <el-row :gutter="12">
      <!-- 左：详情与关系统计 -->
      <el-col :xs="24" :md="8">
        <el-card v-if="detail" class="card" shadow="never">
          <template #header>
            <div class="card-header">
              <div class="title">
                <el-icon><Document /></el-icon>
                <span>{{ detail.name_zh }}</span>
              </div>
              <el-tag :type="tagType(detail.type)" effect="dark">{{ typeLabel(detail.type) }}</el-tag>
            </div>
          </template>
          <el-descriptions :column="1" size="small" border label-width="76">
            <el-descriptions-item label="实体 ID">{{ detail.id }}</el-descriptions-item>
            <el-descriptions-item label="英文名">{{ detail.name_en }}</el-descriptions-item>
            <el-descriptions-item label="说明">{{ detail.desc || "—" }}</el-descriptions-item>
            <el-descriptions-item label="来源">
              <el-link v-if="detail.source_name" :href="detail.source_url || undefined" target="_blank" type="primary">
                {{ detail.source_name }}
              </el-link>
              <span v-else>—</span>
            </el-descriptions-item>
          </el-descriptions>
        </el-card>

        <el-card v-if="relationStats.length" class="card" shadow="never">
          <template #header>
            <div class="card-header">
              <div class="title">
                <el-icon><DataAnalysis /></el-icon>
                <span>关系类型统计</span>
              </div>
            </div>
          </template>
          <div v-for="item in relationStats" :key="item.type" class="relation-item">
            <div class="relation-label">
              <span class="name">{{ RELATION_LABELS[item.type] || item.type }}</span>
              <span class="count">{{ item.count }} 条</span>
            </div>
            <el-progress :percentage="item.percent" :show-text="false" :stroke-width="8" />
          </div>
        </el-card>
      </el-col>

      <!-- 右：子图与邻居 -->
      <el-col :xs="24" :md="16">
        <el-card class="card" shadow="never">
          <template #header>
            <div class="card-header">
              <div class="title">
                <el-icon><Share /></el-icon>
                <span>关联子图</span>
              </div>
              <span class="sub">
                共 {{ neighbors.length }} 个邻居实体，可拖拽 / 缩放，点击节点切换实体
              </span>
            </div>
          </template>
          <div class="chart-legend">
            <span v-for="item in ENTITY_TYPES" :key="item.value" class="legend-item">
              <i class="dot" :style="{ backgroundColor: item.color }"></i>{{ item.label }}
            </span>
            <span class="legend-tip">点击节点可切换当前实体</span>
          </div>
          <ECharts v-if="chartOption" :option="chartOption" :height="620" :onClick="handleChartClick" />
          <el-empty v-else description="搜索结果中的实体将在此显示其关联子图" :image-size="80" />
        </el-card>

        <el-card v-if="neighbors.length" class="card" shadow="never">
          <template #header>
            <div class="card-header">
              <div class="title">
                <el-icon><List /></el-icon>
                <span>邻居实体</span>
              </div>
              <span class="sub">直接关联的实体与关系方向（出边表示当前实体为起点）</span>
            </div>
          </template>
          <el-table :data="neighbors" size="small" height="280" stripe>
            <el-table-column label="关系" width="160">
              <template #default="{ row }">
                <el-tag size="small" effect="plain">{{ RELATION_LABELS[row.relType] || row.relType }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="方向" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="row.direction === 'outgoing' ? 'success' : 'info'" effect="plain">
                  {{ row.direction === "outgoing" ? "出边" : "入边" }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="实体" min-width="180">
              <template #default="{ row }">
                <span class="neighbor-name">{{ row.node.name_zh }}</span>
                <el-tag size="small" :type="tagType(row.node.type)" effect="plain" class="neighbor-type">
                  {{ typeLabel(row.node.type) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="90" align="center">
              <template #default="{ row }">
                <el-button link type="primary" @click="selectEntity(row.node.id)">查看</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts" name="graph">
import { computed, onMounted, ref } from "vue";
import { ElMessage } from "element-plus";

import {
  getEntityDetailApi,
  getGraphOverviewApi,
  getNeighborsApi,
  MedGraphRAG,
  searchEntityApi
} from "@/api/modules/medgraphrag";
import ECharts from "@/components/ECharts/index.vue";
import type { ECOption } from "@/components/ECharts/config";

const ENTITY_TYPES = [
  { value: "Disease", label: "疾病", color: "#ef4444" },
  { value: "Symptom", label: "症状", color: "#f59e0b" },
  { value: "Drug", label: "药品", color: "#3b82f6" },
  { value: "Examination", label: "检查", color: "#10b981" }
];

const RELATION_LABELS: Record<string, string> = {
  HAS_SYMPTOM: "疾病—症状",
  REQUIRES_TEST: "疾病—检查",
  INDICATED_FOR: "药品—适应证",
  HAS_COMPLICATION: "疾病—并发症"
};

const typeLabel = (type: string) => ENTITY_TYPES.find(item => item.value === type)?.label ?? type;
const tagType = (type: string) => {
  const map: Record<string, "danger" | "warning" | "primary" | "success" | "info"> = {
    Disease: "danger",
    Symptom: "warning",
    Drug: "primary",
    Examination: "success"
  };
  return map[type] ?? "info";
};

const overview = ref<MedGraphRAG.Overview | null>(null);
const keyword = ref("高血压");
const entityType = ref("");
const searching = ref(false);
const searched = ref(false);
const results = ref<MedGraphRAG.EntityNode[]>([]);
const detail = ref<MedGraphRAG.EntityNode | null>(null);
const neighbors = ref<MedGraphRAG.Neighbor[]>([]);
const current = ref<MedGraphRAG.EntityNode | null>(null);
const chartOption = ref<ECOption | null>(null);

const statCards = computed(() => {
  const counts = overview.value?.nodeCountsByType ?? {};
  return [
    { label: "实体总数", value: overview.value?.totalNodes ?? 0, color: "#0ea5a4" },
    { label: "关系总数", value: overview.value?.totalRelations ?? 0, color: "#0ea5a4" },
    ...ENTITY_TYPES.map(item => ({ label: item.label, value: counts[item.value] ?? 0, color: item.color }))
  ];
});

const relationStats = computed(() => {
  const counts = overview.value?.relationCountsByType ?? {};
  const max = Math.max(1, ...Object.values(counts));
  return Object.entries(counts)
    .map(([type, count]) => ({
      type,
      count,
      percent: Math.round((count / max) * 100)
    }))
    .sort((a, b) => b.count - a.count);
});

const loadOverview = async () => {
  try {
    const { data } = await getGraphOverviewApi();
    overview.value = data;
  } catch {
    // 拦截器已提示错误，页面保留空状态
  }
};

const search = async () => {
  const kw = keyword.value.trim();
  if (!kw) {
    ElMessage.warning("请输入搜索关键词");
    return;
  }
  searching.value = true;
  try {
    const params: { keyword: string; type?: string } = { keyword: kw };
    if (entityType.value) params.type = entityType.value;
    const { data } = await searchEntityApi(params);
    results.value = data.results;
    searched.value = true;
    if (data.results.length) await selectEntity(data.results[0].id);
  } catch {
    results.value = [];
    searched.value = true;
  } finally {
    searching.value = false;
  }
};

const selectEntity = async (id: string) => {
  try {
    const [detailRes, neighborRes] = await Promise.all([getEntityDetailApi(id), getNeighborsApi(id)]);
    detail.value = detailRes.data;
    current.value = detailRes.data;
    neighbors.value = neighborRes.data.neighbors;
    buildChart(detailRes.data, neighborRes.data.neighbors);
  } catch {
    detail.value = null;
    neighbors.value = [];
    chartOption.value = null;
  }
};

const buildChart = (center: MedGraphRAG.EntityNode, list: MedGraphRAG.Neighbor[]) => {
  const nodeMap = new Map<string, { id: string; name: string; category: number; symbolSize: number }>();
  const categories = ENTITY_TYPES.map(item => ({ name: item.label, itemStyle: { color: item.color } }));
  const categoryIndex = (type: string) => Math.max(0, ENTITY_TYPES.findIndex(item => item.value === type));

  nodeMap.set(center.id, {
    id: center.id,
    name: center.name_zh,
    category: categoryIndex(center.type),
    symbolSize: 52
  });

  const links: { source: string; target: string; value: string }[] = [];
  list.forEach(item => {
    const node = item.node;
    if (!nodeMap.has(node.id)) {
      nodeMap.set(node.id, {
        id: node.id,
        name: node.name_zh,
        category: categoryIndex(node.type),
        symbolSize: 30
      });
    }
    links.push({
      source: item.direction === "outgoing" ? center.id : node.id,
      target: item.direction === "outgoing" ? node.id : center.id,
      value: item.relType
    });
  });

  chartOption.value = {
    tooltip: {
      formatter: (params: any) => {
        if (params.dataType === "edge") return RELATION_LABELS[params.data.value] || params.data.value;
        return `${params.data.name}`;
      }
    },
    legend: {
      show: false
    },
    series: [
      {
        type: "graph",
        layout: "force",
        roam: true,
        draggable: true,
        categories,
        data: Array.from(nodeMap.values()),
        links,
        label: { show: true, position: "right", fontSize: 11, distance: 4 },
        force: { repulsion: 620, edgeLength: [100, 150], gravity: 0.06 },
        lineStyle: { width: 1.2, curveness: 0.12, opacity: 0.7, color: "source" },
        emphasis: { focus: "adjacency", lineStyle: { width: 3 } }
      }
    ]
  } as ECOption;
};

const handleChartClick = (params: any) => {
  if (params?.dataType === "node" && params.data?.id && params.data.id !== current.value?.id) {
    selectEntity(params.data.id);
  }
};

onMounted(async () => {
  await loadOverview();
  await search();
});
</script>

<style scoped lang="scss">
.graph-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  .stat-card {
    border-radius: 8px;
    :deep(.el-card__body) {
      padding: 16px 12px;
      text-align: center;
    }
    .stat-value {
      font-size: 24px;
      font-weight: 700;
      line-height: 1.4;
    }
    .stat-label {
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }
  }
  .card {
    border-radius: 8px;
  }
  .search-bar {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    .search-input {
      flex: 1;
      min-width: 240px;
    }
    .type-select {
      width: 140px;
    }
  }
  .search-result {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    margin-top: 12px;
    .label {
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }
    .result-tag {
      cursor: pointer;
    }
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
    .sub {
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }
  }
  .relation-item {
    margin-bottom: 14px;
    &:last-child {
      margin-bottom: 0;
    }
    .relation-label {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 6px;
      font-size: 13px;
      .count {
        font-size: 12px;
        color: var(--el-text-color-secondary);
      }
    }
  }
  .neighbor-name {
    margin-right: 6px;
  }
  .neighbor-type {
    transform: scale(0.9);
  }
  .chart-legend {
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    align-items: center;
    padding: 0 4px 8px;
    font-size: 12px;
    color: var(--el-text-color-regular);
    .legend-item {
      display: flex;
      gap: 6px;
      align-items: center;
      .dot {
        width: 10px;
        height: 10px;
        border-radius: 50%;
      }
    }
    .legend-tip {
      margin-left: auto;
      color: var(--el-text-color-secondary);
    }
  }
}
</style>
