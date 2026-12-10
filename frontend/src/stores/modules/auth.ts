import { defineStore } from "pinia";
import { computed, ref } from "vue";

import { menuList } from "@/routers/modules/staticRouter";
import { getAllBreadcrumbList, getFlatMenuList, getShowMenuList } from "@/utils";

/**
 * 菜单 Store
 *
 * 本项目为单用户本地演示系统，不包含登录与角色权限，
 * 菜单直接来源于静态路由表（routers/modules/staticRouter.ts），不再请求后端菜单接口。
 */
export const useAuthStore = defineStore("geeker-auth", () => {
  // 菜单列表（与路由同源）
  const authMenuList = ref<Menu.MenuOptions[]>(menuList);
  // 当前页面的 router name
  const routeName = ref<string>("");

  // 菜单列表 ==> 这里的菜单没有经过任何处理
  const authMenuListGet = computed(() => authMenuList.value);
  // 左侧菜单栏渲染，需要剔除 isHide == true
  const showMenuListGet = computed(() => getShowMenuList(authMenuList.value));
  // 扁平化之后的一维数组菜单
  const flatMenuListGet = computed(() => getFlatMenuList(authMenuList.value));
  // 递归处理后的所有面包屑导航列表
  const breadcrumbListGet = computed(() => getAllBreadcrumbList(authMenuList.value));

  // Set RouteName
  const setRouteName = (name: string) => {
    routeName.value = name;
  };

  return {
    authMenuList,
    routeName,
    authMenuListGet,
    showMenuListGet,
    flatMenuListGet,
    breadcrumbListGet,
    setRouteName
  };
});
