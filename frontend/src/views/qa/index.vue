<template>
  <div class="qa-page">
    <!-- 提问区 -->
    <el-card class="card" shadow="never">
      <template #header>
        <div class="card-header">
          <div class="title">
            <el-icon><ChatDotRound /></el-icon>
            <span>医学问答</span>
          </div>
          <span class="sub">选择问答方式后提交，回答会附带本次实际参与生成的检索证据与来源链接</span>
        </div>
      </template>

      <el-input
        v-model="question"
        type="textarea"
        :rows="3"
        maxlength="2000"
        show-word-limit
        resize="none"
        placeholder="请输入医学知识问题，例如：高血压有哪些常见症状？"
        @keydown.ctrl.enter="ask"
      />

      <div class="toolbar">
        <el-radio-group v-model="method">
          <el-radio-button v-for="item in METHODS" :key="item.value" :value="item.value">
            {{ item.label }}
          </el-radio-button>
        </el-radio-group>
        <div class="actions">
          <el-button :disabled="loading" @click="reset">清空</el-button>
          <el-button type="primary" :loading="loading" @click="ask">
            {{ loading ? "生成中…" : "提交问题" }}
          </el-button>
        </div>
      </div>

      <div class="examples">
        <span class="label">示例问题：</span>
        <el-tag v-for="item in EXAMPLES" :key="item" class="example" effect="plain" @click="fillExample(item)">
          {{ item }}
        </el-tag>
      </div>

      <el-alert
        type="info"
        :closable="false"
        show-icon
        class="disclaimer"
        title="本系统仅用于医学知识学习与一般信息查询，不是医疗器械或临床决策系统，回答不能替代医生诊断、治疗建议或处方决定。"
      />
    </el-card>

    <!-- 生成失败提示 -->
    <el-alert v-if="errorMessage" type="error" show-icon :closable="false" :title="errorMessage" class="card" />

    <!-- 回答 -->
    <template v-if="result">
      <el-card class="card" shadow="never">
        <template #header>
          <div class="card-header">
            <div class="title">
              <el-icon><Document /></el-icon>
              <span>模型回答</span>
            </div>
            <div class="tags">
              <el-tag :type="methodTagType" effect="dark">{{ methodLabel(result.method) }}</el-tag>
              <el-tag v-if="elapsed" type="info" effect="plain">耗时 {{ (elapsed / 1000).toFixed(1) }} s</el-tag>
              <el-tag v-if="result.sentences?.length" type="success" effect="plain">
                逐句依据 {{ Math.round((result.evidenceSupportRate ?? 0) * 100) }}%
              </el-tag>
              <el-tag v-if="result.insufficientEvidence" type="warning" effect="dark">证据不足</el-tag>
            </div>
          </div>
        </template>

        <el-alert
          v-if="result.insufficientEvidence"
          type="warning"
          show-icon
          :closable="false"
          class="insufficient"
          title="检索证据不足以完整支持回答"
          description="系统已提示模型明确说明资料不足的部分，未给出缺乏依据的确定性结论。可尝试更具体的疾病名称或换用其他问答方式。"
        />

        <!-- 逐句证据标注：模型内联编号优先，无标注时用字面重合度兜底 -->
        <div v-if="result.sentences?.length" class="answer-sentences">
          <p
            v-for="sentence in result.sentences"
            :key="sentence.index"
            class="answer-sentence"
            :class="`st-${sentence.status}`"
          >
            <span class="sentence-text">{{ sentence.text }}</span>
            <el-tag
              v-for="id in sentence.evidence_ids"
              :key="id"
              size="small"
              class="cite-chip"
              :type="statusTagType(sentence)"
              :effect="sentence.status === 'explicit' ? 'dark' : 'plain'"
              @click="focusEvidence(id)"
            >
              {{ id }}
            </el-tag>
            <el-tag
              v-for="id in sentence.invalid_ids || []"
              :key="'bad-' + id"
              size="small"
              type="danger"
              effect="dark"
              class="cite-chip"
            >
              {{ id }} 不存在
            </el-tag>
          </p>
        </div>
        <div v-else class="answer" v-text="result.answer" />

        <div v-if="result.sentences?.length" class="cite-legend">
          <span><i class="dot explicit"></i>模型逐句标注 / 字面高重合</span>
          <span><i class="dot partial"></i>部分重合</span>
          <span><i class="dot none"></i>未找到直接依据</span>
          <span class="tip">点击编号可定位到下方证据</span>
        </div>

        <div v-if="result.matchedEntities?.length" class="matched">
          <span class="label">图谱实体识别：</span>
          <el-tag v-for="item in result.matchedEntities" :key="item" type="success" effect="plain" size="small">
            {{ item }}
          </el-tag>
        </div>
      </el-card>

      <!-- 图谱结构化证据 -->
      <el-card v-if="graphEvidence.length" class="card" shadow="never">
        <template #header>
          <div class="card-header">
            <div class="title">
              <el-icon><Share /></el-icon>
              <span>知识图谱证据</span>
            </div>
            <span class="sub">共 {{ graphEvidence.length }} 条结构化事实</span>
          </div>
        </template>
        <ul class="fact-list">
          <li v-for="(item, index) in graphEvidence" :key="index" :id="evidenceDomId(item, index)">
            <span class="fact-index">{{ item.evidence_id || index + 1 }}</span>
            <span class="fact-text">{{ item.content }}</span>
          </li>
        </ul>
      </el-card>

      <!-- 文本片段证据 -->
      <el-card v-if="textEvidence.length" class="card" shadow="never">
        <template #header>
          <div class="card-header">
            <div class="title">
              <el-icon><Collection /></el-icon>
              <span>文本检索证据</span>
            </div>
            <span class="sub">按向量相似度排序，共 {{ textEvidence.length }} 条</span>
          </div>
        </template>
        <el-collapse>
          <el-collapse-item v-for="(item, index) in textEvidence" :key="index" :name="String(index)">
            <template #title>
              <div class="evidence-title" :id="evidenceDomId(item, index)">
                <span class="evidence-name">{{ item.evidence_id || `证据${index + 1}` }}：{{ item.title }}</span>
                <el-tag v-if="item.score !== null" size="small" effect="plain" class="score">
                  相似度 {{ item.score.toFixed(3) }}
                </el-tag>
              </div>
            </template>
            <p class="evidence-content">{{ item.content }}</p>
            <div v-if="item.source_name" class="evidence-source">
              来源：<el-link :href="item.source_url || undefined" target="_blank" type="primary" :underline="false">
                {{ item.source_name }}
              </el-link>
            </div>
          </el-collapse-item>
        </el-collapse>
      </el-card>

      <!-- 来源汇总 -->
      <el-card v-if="result.sources.length" class="card" shadow="never">
        <template #header>
          <div class="card-header">
            <div class="title">
              <el-icon><Link /></el-icon>
              <span>参考来源</span>
            </div>
            <span class="sub">来源链接仅说明资料出处，不逐句证明回答内容</span>
          </div>
        </template>
        <div class="source-list">
          <div v-for="(item, index) in result.sources" :key="index" class="source-item">
            <el-icon><Link /></el-icon>
            <el-link :href="item.url || undefined" target="_blank" type="primary" :underline="false">
              {{ item.name || item.url || "未标注来源" }}
            </el-link>
          </div>
        </div>
      </el-card>
    </template>

    <el-empty v-else-if="!loading && !errorMessage" description="输入医学问题并选择问答方式，开始提问" class="empty" />
  </div>
</template>

<script setup lang="ts" name="qa">
import { computed, ref } from "vue";

import { askQuestionApi, MedGraphRAG } from "@/api/modules/medgraphrag";

const METHODS: { value: MedGraphRAG.QaMethod; label: string }[] = [
  { value: "llm", label: "LLM 直答（对照）" },
  { value: "rag", label: "普通 RAG" },
  { value: "graphrag", label: "GraphRAG 联合检索" }
];

const EXAMPLES = [
  "高血压有哪些常见症状？",
  "二甲双胍是治疗什么的？",
  "糖尿病可能引起哪些并发症？",
  "心梗需要做哪些检查？"
];

const question = ref("");
const method = ref<MedGraphRAG.QaMethod>("graphrag");
const loading = ref(false);
const errorMessage = ref("");
const elapsed = ref(0);
const result = ref<MedGraphRAG.AskResult | null>(null);

const methodLabel = (value: MedGraphRAG.QaMethod) => METHODS.find(item => item.value === value)?.label ?? value;

const methodTagType = computed(() => {
  const map = { llm: "info", rag: "warning", graphrag: "success" } as const;
  return map[result.value?.method ?? "llm"];
});

const graphEvidence = computed(() => result.value?.evidence.filter(item => item.type === "graph") ?? []);
const textEvidence = computed(() => result.value?.evidence.filter(item => item.type === "text") ?? []);

/** 证据在 DOM 中的锚点 id，供逐句编号点击定位 */
const evidenceDomId = (item: MedGraphRAG.Evidence, index: number) => `ev-${item.evidence_id || index + 1}`;

const statusTagType = (sentence: MedGraphRAG.Sentence) => {
  if (sentence.status === "explicit" || sentence.status === "inferred") return "success";
  if (sentence.status === "partial") return "warning";
  return "info";
};

const focusEvidence = (evidenceId: string) => {
  const target = document.getElementById(`ev-${evidenceId}`);
  if (!target) return;
  target.scrollIntoView({ behavior: "smooth", block: "center" });
  target.classList.add("ev-flash");
  window.setTimeout(() => target.classList.remove("ev-flash"), 1600);
};

const fillExample = (value: string) => {
  question.value = value;
};

const reset = () => {
  question.value = "";
  result.value = null;
  errorMessage.value = "";
  elapsed.value = 0;
};

const ask = async () => {
  const content = question.value.trim();
  if (!content) {
    errorMessage.value = "请输入问题内容";
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  const start = performance.now();
  try {
    // loading: false 已关闭全屏遮罩，这里用按钮 loading 表达等待状态
    const { data } = await askQuestionApi({ question: content, method: method.value });
    result.value = data;
  } catch (error) {
    result.value = null;
    errorMessage.value = error instanceof Error ? error.message : "问答请求失败，请确认后端服务已启动";
  } finally {
    elapsed.value = Math.round(performance.now() - start);
    loading.value = false;
  }
};
</script>

<style scoped lang="scss">
.qa-page {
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
    .sub {
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }
    .tags {
      display: flex;
      gap: 8px;
      align-items: center;
    }
  }
  .toolbar {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    align-items: center;
    justify-content: space-between;
    margin-top: 14px;
  }
  .examples {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    margin-top: 14px;
    .label {
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }
    .example {
      cursor: pointer;
    }
  }
  .disclaimer {
    margin-top: 14px;
  }
  .insufficient {
    margin-bottom: 12px;
  }
  .answer {
    font-size: 14px;
    line-height: 1.9;
    color: var(--el-text-color-primary);
    white-space: pre-wrap;
    word-break: break-word;
  }
  .answer-sentences {
    display: flex;
    flex-direction: column;
    gap: 4px;
    .answer-sentence {
      margin: 0;
      font-size: 14px;
      line-height: 1.95;
      color: var(--el-text-color-primary);
      word-break: break-word;
      .sentence-text {
        margin-right: 4px;
      }
      .cite-chip {
        margin-left: 3px;
        cursor: pointer;
        vertical-align: baseline;
      }
      &.st-none {
        color: var(--el-text-color-secondary);
      }
    }
  }
  .cite-legend {
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    align-items: center;
    padding-top: 12px;
    margin-top: 12px;
    font-size: 12px;
    color: var(--el-text-color-secondary);
    border-top: 1px dashed var(--el-border-color-lighter);
    .dot {
      display: inline-block;
      width: 8px;
      height: 8px;
      margin-right: 5px;
      border-radius: 50%;
      &.explicit {
        background-color: var(--el-color-success);
      }
      &.partial {
        background-color: var(--el-color-warning);
      }
      &.none {
        background-color: var(--el-border-color);
      }
    }
    .tip {
      margin-left: auto;
    }
  }
  .ev-flash {
    border-radius: 6px;
    outline: 2px solid var(--el-color-primary);
    outline-offset: 3px;
    transition: outline-color 0.3s ease;
  }
  .matched {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
    padding-top: 14px;
    margin-top: 14px;
    border-top: 1px solid var(--el-border-color-lighter);
    .label {
      font-size: 12px;
      color: var(--el-text-color-secondary);
    }
  }
  .fact-list {
    padding: 0;
    margin: 0;
    list-style: none;
    li {
      display: flex;
      gap: 10px;
      align-items: flex-start;
      padding: 8px 0;
      border-bottom: 1px dashed var(--el-border-color-lighter);
      &:last-child {
        border-bottom: none;
      }
      .fact-index {
        flex: none;
        min-width: 44px;
        height: 20px;
        padding: 0 6px;
        font-size: 11px;
        line-height: 20px;
        color: var(--el-color-primary);
        text-align: center;
        white-space: nowrap;
        background-color: var(--el-color-primary-light-9);
        border-radius: 10px;
      }
      .fact-text {
        font-size: 13px;
        line-height: 1.7;
      }
    }
  }
  .evidence-title {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    .evidence-name {
      font-size: 13px;
    }
  }
  .evidence-content {
    margin: 4px 0 8px;
    font-size: 13px;
    line-height: 1.8;
    color: var(--el-text-color-regular);
  }
  .evidence-source {
    font-size: 12px;
    color: var(--el-text-color-secondary);
  }
  .source-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
    .source-item {
      display: flex;
      gap: 6px;
      align-items: center;
      font-size: 13px;
    }
  }
  .empty {
    padding: 40px 0;
    background-color: var(--el-bg-color);
    border-radius: 8px;
  }
}
</style>
