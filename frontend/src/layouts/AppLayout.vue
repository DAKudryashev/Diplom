<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NLayout, NLayoutSider, NLayoutHeader, NLayoutContent, NMenu, NButton, NSpace } from 'naive-ui'
import { logout } from '../api/auth'

const route = useRoute()
const router = useRouter()

const menuOptions = [
  { label: 'Устройства', key: 'targets' },
  { label: 'Наборы распространения', key: 'distribution-sets' },
  { label: 'Программные модули', key: 'software-modules' },
  { label: 'Развертывания', key: 'rollouts' },
]

const activeKey = computed(() => route.name)

function onMenuUpdate(key) {
  router.push({ name: key })
}

async function onLogout() {
  await logout()
  router.push({ name: 'login' })
}
</script>

<template>
  <n-layout has-sider class="app-shell">
    <n-layout-sider bordered width="220" content-style="padding: 12px 0;">
      <div class="brand">OTA Сервер</div>
      <n-menu
        :value="activeKey"
        :options="menuOptions"
        @update:value="onMenuUpdate"
      />
    </n-layout-sider>
    <n-layout>
      <n-layout-header bordered class="app-header">
        <n-space justify="space-between" align="center" style="width: 100%;">
          <span class="page-title">{{ route.meta.title || menuOptions.find((m) => m.key === activeKey)?.label }}</span>
          <n-button quaternary @click="onLogout">Выйти</n-button>
        </n-space>
      </n-layout-header>
      <n-layout-content content-style="padding: 20px;">
        <router-view />
      </n-layout-content>
    </n-layout>
  </n-layout>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
}

.brand {
  display: block;
  font-weight: 600;
  font-size: 16px;
  padding: 8px 20px 16px;
}

.app-header {
  padding: 0 20px;
  height: 56px;
  display: flex;
  align-items: center;
}

.page-title {
  font-size: 18px;
  font-weight: 500;
}
</style>
