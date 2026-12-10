import { RouteRecordRaw } from "vue-router";

/**
 * 健康风险评估路由（新增模块）
 *
 * 全部为 /layout 下的一级路由（不嵌套），因此不需要改动 Main 里的 router-view；
 * 菜单单独在 staticRouter.ts 中组织为「健康风险评估」二级菜单。
 * 症状填写/问卷/报告属于流程中间页，标记 isHide 且不缓存，避免草稿串页。
 */
const healthRoutes: RouteRecordRaw[] = [
  {
    path: "/health-assessment",
    name: "healthAssessment",
    component: () => import("@/views/health-assessment/index.vue"),
    meta: {
      icon: "FirstAidKit",
      title: "评估首页",
      isHide: false,
      isFull: false,
      isAffix: false,
      isKeepAlive: true
    }
  },
  {
    path: "/health-assessment/diseases",
    name: "healthAssessmentDiseases",
    component: () => import("@/views/health-assessment/diseases.vue"),
    meta: {
      icon: "List",
      title: "评估项目",
      isHide: false,
      isFull: false,
      isAffix: false,
      isKeepAlive: true
    }
  },
  {
    path: "/health-assessment/history",
    name: "healthAssessmentHistory",
    component: () => import("@/views/health-assessment/history.vue"),
    meta: {
      icon: "Clock",
      title: "评估记录",
      isHide: false,
      isFull: false,
      isAffix: false,
      isKeepAlive: true
    }
  },
  {
    path: "/health-assessment/disease/:diseaseId",
    name: "healthAssessmentDisease",
    component: () => import("@/views/health-assessment/disease.vue"),
    meta: {
      title: "评估项目详情",
      isHide: true,
      isFull: false,
      isAffix: false,
      isKeepAlive: false
    }
  },
  {
    path: "/health-assessment/record/:recordId/symptoms",
    name: "healthAssessmentSymptoms",
    component: () => import("@/views/health-assessment/symptoms.vue"),
    meta: {
      title: "症状填写",
      isHide: true,
      isFull: false,
      isAffix: false,
      isKeepAlive: false
    }
  },
  {
    path: "/health-assessment/record/:recordId/questionnaire",
    name: "healthAssessmentQuestionnaire",
    component: () => import("@/views/health-assessment/questionnaire.vue"),
    meta: {
      title: "评估问卷",
      isHide: true,
      isFull: false,
      isAffix: false,
      isKeepAlive: false
    }
  },
  {
    path: "/health-assessment/record/:recordId/report",
    name: "healthAssessmentReport",
    component: () => import("@/views/health-assessment/report.vue"),
    meta: {
      title: "评估报告",
      isHide: true,
      isFull: false,
      isAffix: false,
      isKeepAlive: false
    }
  }
];

export default healthRoutes;
