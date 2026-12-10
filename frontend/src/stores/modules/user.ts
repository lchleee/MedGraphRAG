import { defineStore } from "pinia";
import { ref } from "vue";

import type { UserState } from "@/stores/interface";

/**
 * 用户 Store
 *
 * 本项目为单用户本地演示系统，不包含登录与鉴权，
 * 这里仅保存用于页面展示的用户名（不涉及任何真实用户信息）。
 */
export const useUserStore = defineStore(
  "geeker-user",
  () => {
    const userInfo = ref<UserState["userInfo"]>({ name: "MedGraphRAG 演示" });
    const setUserInfo = (newUserInfo: UserState["userInfo"]) => {
      userInfo.value = newUserInfo;
    };

    return {
      userInfo,
      setUserInfo
    };
  },
  {
    persist: {
      key: "geeker-user",
      storage: localStorage
    }
  }
);
