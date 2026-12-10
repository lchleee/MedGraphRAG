<template>
  <div class="avatar">
    <el-tooltip :content="username" placement="bottom">
      <el-avatar :size="40" class="avatar-img">
        <el-icon :size="20"><UserFilled /></el-icon>
      </el-avatar>
    </el-tooltip>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";

import { useUserStore } from "@/stores/modules/user";

const userStore = useUserStore();
const username = computed(() => userStore.userInfo.name);
</script>

<style scoped lang="scss">
.avatar {
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: default;
  .avatar-img {
    color: #ffffff;
    background-color: var(--el-color-primary);
  }
}
</style>
