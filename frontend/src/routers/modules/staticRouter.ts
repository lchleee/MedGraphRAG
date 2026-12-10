import { RouteRecordRaw } from "vue-router";

import { HOME_URL } from "@/config";
import healthRoutes from "@/routers/modules/healthRouter";

/**
 * 业务页面路由（MedGraphRAG 三个页面）
 * 既是路由表，也是左侧菜单的数据来源，保证菜单与路由永远一致。
 */
const pageRoutes: RouteRecordRaw[] = [
  {
    path: "/qa",
    name: "qa",
    component: () => import("@/views/qa/index.vue"),
    meta: {
      icon: "ChatDotRound",
      title: "医学问答",
      isHide: false,
      isFull: false,
      isAffix: true,
      isKeepAlive: true
    }
  },

  {
    path: "/graph",
    name: "graph",
    component: () => import("@/views/graph/index.vue"),
    meta: {
      icon: "Share",
      title: "知识图谱",
      isHide: false,
      isFull: false,
      isAffix: false,
      isKeepAlive: true
    }
  },
  {
    path: "/evaluation",
    name: "evaluation",
    component: () => import("@/views/evaluation/index.vue"),
    meta: {
      icon: "TrendCharts",
      title: "实验对比",
      isHide: false,
      isFull: false,
      isAffix: false,
      isKeepAlive: true
    }
  }
];

/**
 * 左侧菜单数据（Menu.MenuOptions[]），由路由表派生，无需请求后端菜单接口。
 * 路由的 meta 与菜单 meta 在运行时是同一份对象（含 icon/title/isHide 等全部字段），
 * 这里仅因 RouteMeta 为索引签名类型而需要一次类型断言。
 *
 * 健康风险评估（新增）在菜单中显示为二级菜单，但其路由是一级路由：
 * 这样既满足导航结构，又不必改动布局层（Main 只有一层 router-view）。
 */
const healthMenuChildren = healthRoutes
  .filter(item => !item.meta?.isHide)
  .map(item => ({
    path: item.path,
    name: item.name as string,
    meta: item.meta
  }));

export const menuList = [
  ...pageRoutes.map(item => ({
    path: item.path,
    name: item.name as string,
    meta: item.meta
  })),
  {
    path: "/health-assessment-group",
    name: "healthAssessmentGroup",
    meta: {
      icon: "FirstAidKit",
      title: "健康风险评估",
      isHide: false,
      isFull: false,
      isAffix: false,
      isKeepAlive: false
    },
    children: healthMenuChildren
  }
] as unknown as Menu.MenuOptions[];

/**
 * staticRouter (静态路由)
 */
export const staticRouter: RouteRecordRaw[] = [
  {
    path: "/",
    redirect: HOME_URL
  },
  {
    path: "/layout",
    name: "layout",
    component: () => import("@/layouts/index.vue"),
    redirect: HOME_URL,
    children: [...pageRoutes, ...healthRoutes]
  }
];

/**
 * errorRouter (错误页面路由)
 */
export const errorRouter: RouteRecordRaw[] = [
  {
    path: "/403",
    name: "403",
    component: () => import("@/components/ErrorMessage/403.vue"),
    meta: { title: "403页面" }
  },
  {
    path: "/404",
    name: "404",
    component: () => import("@/components/ErrorMessage/404.vue"),
    meta: { title: "404页面" }
  },
  {
    path: "/500",
    name: "500",
    component: () => import("@/components/ErrorMessage/500.vue"),
    meta: { title: "500页面" }
  },
  // Resolve refresh page, route warnings
  {
    path: "/:pathMatch(.*)*",
    component: () => import("@/components/ErrorMessage/404.vue")
  }
];
