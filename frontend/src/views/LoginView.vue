<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  NCard,
  NForm,
  NFormItem,
  NInput,
  NButton,
  NSpace,
  useMessage,
} from 'naive-ui'
import { login } from '../api/auth'
import { getErrorMessage } from '../api/client'

const router = useRouter()
const route = useRoute()
const message = useMessage()

const username = ref('')
const password = ref('')
const loading = ref(false)

async function onSubmit() {
  if (!username.value.trim() || !password.value) {
    message.warning('Введите логин и пароль')
    return
  }

  loading.value = true
  try {
    await login(username.value.trim(), password.value)
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/targets'
    router.push(redirect)
  } catch (error) {
    message.error(getErrorMessage(error, 'Не удалось войти'))
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <n-card title="OTA Сервер" style="width: 400px; max-width: 100%;">
      <n-form @submit.prevent="onSubmit">
        <n-form-item label="Логин">
          <n-input v-model:value="username" autocomplete="username" placeholder="Введите логин" />
        </n-form-item>
        <n-form-item label="Пароль">
          <n-input
            v-model:value="password"
            type="password"
            show-password-on="click"
            autocomplete="current-password"
            placeholder="Введите пароль"
            @keyup.enter="onSubmit"
          />
        </n-form-item>
        <n-space justify="end">
          <n-button type="primary" :loading="loading" attr-type="submit">
            Войти
          </n-button>
        </n-space>
      </n-form>
    </n-card>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: #f5f5f7;
}
</style>
