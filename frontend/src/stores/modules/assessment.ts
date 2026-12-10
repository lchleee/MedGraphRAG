import { defineStore } from "pinia";
import { ref } from "vue";

import type { HealthAssessment } from "@/api/modules/healthAssessment";

/**
 * 单次健康评估的草稿状态
 *
 * 用于「症状填写 → 问卷 → 报告」之间的数据传递，写入 sessionStorage：
 * 刷新页面不会丢失，关闭标签页后自动清除。草稿不含任何身份信息。
 */
export const useAssessmentStore = defineStore(
  "medgraphrag-assessment",
  () => {
    const recordId = ref<string>("");
    const diseaseId = ref<string>("");
    const diseaseName = ref<string>("");
    const rawText = ref<string>("");
    const symptoms = ref<HealthAssessment.Symptom[]>([]);
    const answers = ref<Record<string, unknown>>({});

    const setDraft = (payload: { recordId: string; diseaseId: string; diseaseName?: string; rawText?: string }) => {
      recordId.value = payload.recordId;
      diseaseId.value = payload.diseaseId;
      diseaseName.value = payload.diseaseName ?? "";
      rawText.value = payload.rawText ?? "";
      symptoms.value = [];
      answers.value = {};
    };

    const setSymptoms = (list: HealthAssessment.Symptom[], text?: string) => {
      symptoms.value = list;
      if (text !== undefined) rawText.value = text;
    };

    const setAnswers = (value: Record<string, unknown>) => {
      answers.value = value;
    };

    const reset = () => {
      recordId.value = "";
      diseaseId.value = "";
      diseaseName.value = "";
      rawText.value = "";
      symptoms.value = [];
      answers.value = {};
    };

    return { recordId, diseaseId, diseaseName, rawText, symptoms, answers, setDraft, setSymptoms, setAnswers, reset };
  },
  {
    persist: {
      key: "medgraphrag-assessment",
      storage: sessionStorage
    }
  }
);
