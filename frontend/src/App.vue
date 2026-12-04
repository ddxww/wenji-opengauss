<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { configureUnauthorizedHandler, wenjiApi } from './api/api.js'
import AuthPage from './auth/AuthPage.vue'
import Workspace from './workspace/Workspace.vue'

function readPath() {
  const path = location.pathname.replace(/\/$/, '')
  return /^\/(login|register|stats|settings|(?:prompts|records)(?:\/[1-9]\d*)?)$/.test(path) ? path : '/login'
}

const path = ref(readPath())
const user = ref(null)
const checkError = ref('')
const registration = ref('')
const authMode = computed(() => path.value === '/register' ? 'register' : 'login')
const publicPage = computed(() => ['/login', '/register'].includes(path.value))

function navigate(target, replace = false) {
  if (location.pathname === target) return
  if (replace) history.replaceState(null, '', target)
  else history.pushState(null, '', target)
  path.value = target
  window.scrollTo(0, 0)
}

function onBack() {
  registration.value = ''
  path.value = readPath()
}

function signedOut() {
  user.value = null
  registration.value = ''
  navigate('/login', true)
}

function signedIn(username) {
  registration.value = ''
  user.value = { username }
  navigate('/prompts', true)
}

async function checkSession() {
  checkError.value = ''
  try {
    const session = await wenjiApi.me()
    user.value = session.user ?? session
  } catch (error) {
    if (error.status === 401) signedOut()
    else checkError.value = error.message
  }
}

onMounted(() => {
  window.addEventListener('popstate', onBack)
  configureUnauthorizedHandler(signedOut)
})
onUnmounted(() => {
  window.removeEventListener('popstate', onBack)
  configureUnauthorizedHandler(() => {})
})

watch(path, () => {
  if (!publicPage.value && !user.value) checkSession()
}, { immediate: true })
</script>

<template>
  <AuthPage
    v-if="publicPage"
    :key="path"
    :mode="authMode"
    :initial-username="registration"
    :notice="registration ? '账号创建成功，请登录。' : ''"
    @switch-page="target => { registration = ''; navigate(target) }"
    @registered="name => { registration = name; navigate('/login', true) }"
    @signed-in="signedIn"
  />
  <Workspace v-else-if="user" :path="path" :user="user" @navigate="navigate" @signed-out="signedOut" />
  <main v-else class="session-state">
    <p v-if="checkError" role="alert">{{ checkError }}</p>
    <template v-if="checkError">
      <button class="tool-button" @click="checkSession">重试</button>
      <a href="/login" @click.prevent="signedOut">返回登录</a>
    </template>
    <p v-else role="status">正在检查登录状态…</p>
  </main>
</template>
