import { createRouter, createWebHashHistory, createWebHistory } from "vue-router";

import NProgress from "@/config/nprogress";
import { errorRouter, staticRouter } from "@/routers/modules/staticRouter";
import { useAuthStore } from "@/stores/modules/auth";

const mode = import.meta.env.VITE_ROUTER_MODE;

const routerMode = {
  hash: () => createWebHashHistory(),
  history: () => createWebHistory()
};

/**
 * @description 本项目为单用户本地演示系统，不包含登录与权限体系，
 * 路由表为静态路由（问答 / 图谱 / 实验对比），菜单与路由同源。
 * */
const router = createRouter({
  history: routerMode[mode](),
  routes: [...staticRouter, ...errorRouter],
  strict: false,
  scrollBehavior: () => ({ left: 0, top: 0 })
});

/**
 * @description 路由拦截 beforeEach
 * */
router.beforeEach((to, from, next) => {
  const authStore = useAuthStore();

  // 1.NProgress 开始
  NProgress.start();

  // 2.动态设置标题
  const title = import.meta.env.VITE_GLOB_APP_TITLE;
  document.title = to.meta.title ? `${to.meta.title} - ${title}` : title;

  // 3.记录当前路由 name（用于按钮权限筛选与标签页）
  authStore.setRouteName(to.name as string);

  // 4.正常访问页面
  next();
});

/**
 * @description 路由跳转错误
 * */
router.onError(error => {
  NProgress.done();
  console.warn("路由错误", error.message);
});

/**
 * @description 路由跳转结束
 * */
router.afterEach(() => {
  NProgress.done();
});

export default router;
