<template>
  <div class="assessment-home">
    <el-card class="hero" shadow="never">
      <div class="hero-main">
        <div class="hero-text">
          <h2>健康风险评估</h2>
          <p>
            通过结构化问卷收集症状，由<strong>规则引擎</strong>独立计算筛查等级，再结合现有
            <strong>医学知识图谱</strong>与<strong>医学文本证据</strong>给出可溯源的说明。 本模块复用项目已有的 Neo4j、ChromaDB
            与大模型服务，不另建知识库。
          </p>
          <div class="hero-tags">
            <el-tag effect="plain" type="success">规则引擎定级</el-tag>
            <el-tag effect="plain" type="warning">模型只做解释</el-tag>
            <el-tag effect="plain">证据可溯源</el-tag>
            <el-tag effect="plain" type="info">演示版问卷</el-tag>
          </div>
        </div>
        <div class="hero-actions">
          <el-button type="primary" size="large" @click="goList">
            <el-icon><FirstAidKit /></el-icon>
            选择评估项目
          </el-button>
          <el-button size="large" @click="goHistory">
            <el-icon><Clock /></el-icon>
            查看评估记录
          </el-button>
        </div>
      </div>

      <el-alert type="warning" :closable="false" show-icon class="disclaimer" :title="disclaimer">
        <template #default>
          <p>评估结果不等于医学诊断，不推荐处方药，也不给出个体化用药剂量。</p>
          <p>系统按浏览器匿名会话保存记录，清除 Cookie 或更换设备后无法找回历史记录。</p>
        </template>
      </el-alert>
    </el-card>

    <div v-if="loading" class="loading-box">
      <el-skeleton :rows="4" animated />
    </div>
    <el-alert v-else-if="errorMessage" type="error" show-icon :closable="false" :title="errorMessage">
      <el-button type="primary" link @click="load">重新加载</el-button>
    </el-alert>

    <el-row v-else :gutter="12">
      <el-col v-for="item in diseases" :key="item.id" :xs="24" :sm="12" :md="8">
        <el-card shadow="hover" class="project-card">
          <template #header>
            <div class="card-header">
              <div class="title">
                <el-icon><component :is="item.icon || 'FirstAidKit'" /></el-icon>
                <span>{{ item.shortName }}</span>
              </div>
              <el-tag size="small" effect="plain" type="info">{{ item.statusLabel }}</el-tag>
            </div>
          </template>

          <p class="summary">{{ item.summary }}</p>

          <div class="meta">
            <span>
              <el-icon><Timer /></el-icon>
              约 {{ item.estimatedMinutes }} 分钟
            </span>
            <span>
              <el-icon><Document /></el-icon>
              共 {{ item.questionCount ?? "—" }} 题
              <span v-if="item.conditionalQuestionCount">（含 {{ item.conditionalQuestionCount }} 道条件题）</span>
            </span>
            <span v-if="item.graph.diseaseName">
              <el-icon><Share /></el-icon>
              图谱：{{ item.graph.diseaseName }}
            </span>
          </div>

          <el-alert
            v-if="!item.graph.diseaseId"
            type="info"
            :closable="false"
            show-icon
            class="graph-gap"
            title="知识图谱暂无该疾病节点"
          >
            <template #default>本次只提供症状相关证据，报告中会明确标注该缺口。</template>
          </el-alert>

          <div class="card-footer">
            <el-button type="primary" plain @click="openDisease(item)">开始评估</el-button>
            <el-button link @click="openIntro(item)">查看介绍</el-button>
          </div>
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
          <span class="sub">规则结果与模型解释严格分离，危险信号优先级最高</span>
        </div>
      </template>

      <el-steps :active="5" align-center finish-status="success">
        <el-step title="选择项目" description="了解适用人群与不适用情况" />
        <el-step title="填写症状" description="AI 抽取后由你确认或修改" />
        <el-step title="完成问卷" description="单选 / 多选 / 数值题" />
        <el-step title="规则评估" description="规则引擎定级并检查危险信号" />
        <el-step title="查看报告" description="规则结果 + 图谱与文本证据 + 解释" />
      </el-steps>
    </el-card>

    <el-card class="card" shadow="never">
      <template #header>
        <div class="card-header">
          <div class="title">
            <el-icon><InfoFilled /></el-icon>
            <span>使用须知</span>
          </div>
        </div>
      </template>
      <ul class="notice-list">
        <li><strong>不是诊断工具：</strong>筛查等级只表示「是否建议进一步就医评估」，不代表患有或没有某种疾病。</li>
        <li>
          <strong>问卷为演示版：</strong>题目为项目作者自撰，未使用 ID Migraine™、ISI、GerdQ 等需授权量表的原文，
          结果不可与这些量表的分数互相换算。
        </li>
        <li><strong>模型不能改等级：</strong>风险等级只由规则引擎计算，大模型仅生成解释性文字；证据缺失时会如实说明。</li>
        <li><strong>匿名会话：</strong>记录按浏览器会话保存，没有账号体系；公用电脑上请勿填写。</li>
      </ul>
    </el-card>
  </div>
</template>

<script setup lang="ts" name="healthAssessmentHome">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";

import { listDiseasesApi, type HealthAssessment } from "@/api/modules/healthAssessment";

const router = useRouter();

const diseases = ref<HealthAssessment.Disease[]>([]);
const disclaimer = ref("本模块仅用于健康风险筛查与医学知识学习，不是医学诊断。");
const loading = ref(true);
const errorMessage = ref("");

const load = async () => {
  loading.value = true;
  errorMessage.value = "";
  try {
    const { data } = await listDiseasesApi();
    diseases.value = data.diseases;
    disclaimer.value = data.disclaimer || disclaimer.value;
  } catch (error) {
    errorMessage.value = (error as Error).message || "评估项目加载失败";
  } finally {
    loading.value = false;
  }
};

const goList = () => router.push("/health-assessment/diseases");
const goHistory = () => router.push("/health-assessment/history");
const openDisease = (item: HealthAssessment.Disease) => router.push(`/health-assessment/disease/${item.id}`);
const openIntro = (item: HealthAssessment.Disease) =>
  router.push({ path: `/health-assessment/disease/${item.id}`, query: { mode: "intro" } });

onMounted(load);
</script>

<style scoped lang="scss">
.assessment-home {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.hero {
  :deep(.el-card__body) {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
}

.hero-main {
  display: flex;
  gap: 24px;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
}

.hero-text {
  max-width: 720px;

  h2 {
    margin: 0 0 8px;
    font-size: 22px;
    font-weight: 600;
  }

  p {
    margin: 0 0 10px;
    color: var(--el-text-color-regular);
    line-height: 1.7;
  }

  strong {
    color: var(--el-color-primary);
  }
}

.hero-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.hero-actions {
  display: flex;
  gap: 8px;
  align-items: center;
}

.disclaimer {
  :deep(.el-alert__description) p {
    margin: 2px 0;
  }
}

.project-card {
  height: 100%;
  margin-bottom: 12px;

  :deep(.el-card__body) {
    display: flex;
    flex-direction: column;
    gap: 12px;
    height: 100%;
  }
}

.card-header {
  display: flex;
  gap: 8px;
  align-items: center;
  justify-content: space-between;

  .title {
    display: flex;
    gap: 6px;
    align-items: center;
    font-weight: 600;
  }

  .sub {
    font-size: 12px;
    color: var(--el-text-color-secondary);
  }
}

.summary {
  flex: 1;
  margin: 0;
  color: var(--el-text-color-regular);
  line-height: 1.6;
}

.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  font-size: 12px;
  color: var(--el-text-color-secondary);

  span {
    display: inline-flex;
    gap: 4px;
    align-items: center;
  }
}

.graph-gap {
  :deep(.el-alert__content) {
    font-size: 12px;
  }
}

.card-footer {
  display: flex;
  gap: 8px;
  align-items: center;
}

.notice-list {
  padding-left: 18px;
  margin: 0;
  line-height: 1.9;
  color: var(--el-text-color-regular);
}

.loading-box {
  padding: 12px;
  background-color: var(--el-bg-color);
  border-radius: 4px;
}
</style>
