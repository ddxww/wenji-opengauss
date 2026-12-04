<script setup>
import { computed, nextTick, ref } from 'vue'
import { wenjiApi } from '../api/api.js'
import Icon from '../components/Icon.vue'
import hero from './assets/login-hero.png'

const props = defineProps({
  mode: { type: String, required: true },
  initialUsername: { type: String, default: '' },
  notice: { type: String, default: '' },
})
const emit = defineEmits(['switch-page', 'registered', 'signed-in'])

const registering = computed(() => props.mode === 'register')
const alternatePath = computed(() => registering.value ? '/login' : '/register')
const action = computed(() => registering.value ? '创建账号' : '登录')
const username = ref(props.initialUsername)
const password = ref('')
const confirmation = ref('')
const usernameInput = ref(null)
const confirmInput = ref(null)
const passwordVisible = ref(false)
const pending = ref(false)
const error = ref('')
const invalidField = ref('')

function clearError() {
  error.value = ''
  invalidField.value = ''
}

function switchPage(event) {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
  event.preventDefault()
  emit('switch-page', alternatePath.value)
}

async function showFieldError(field, message, input) {
  invalidField.value = field
  error.value = message
  await nextTick()
  input?.focus()
}

async function submit() {
  if (pending.value) return
  clearError()

  const name = username.value.trim()
  if (!name) {
    await showFieldError('username', '请输入用户名', usernameInput.value)
    return
  }
  if (registering.value && password.value !== confirmation.value) {
    await showFieldError('confirmation', '两次输入的密码不一致', confirmInput.value)
    return
  }

  const credentials = { username: name, password: password.value }
  pending.value = true
  try {
    if (registering.value) {
      await wenjiApi.register({ ...credentials, confirm_password: confirmation.value })
      emit('registered', name)
    } else {
      const data = await wenjiApi.login(credentials)
      emit('signed-in', data.user?.username ?? data.username ?? name)
    }
  } catch (failure) {
    if (!registering.value && (failure.status === 401 || failure.code === 'INVALID_CREDENTIALS')) {
      error.value = '用户名或密码错误'
      invalidField.value = 'password'
      password.value = ''
      passwordVisible.value = false
    } else {
      error.value = failure.errors?.[0]?.reason || failure.message || `${action.value}失败，请重试。`
    }
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <main class="auth-page">
    <section class="auth-visual" aria-label="问迹">
      <img class="auth-hero-image" :src="hero" alt="" />
      <div class="auth-brand">
        <div class="brand-mark"><Icon name="trail" :size="21" /></div>
        <span>问迹</span>
      </div>
      <div class="auth-visual-copy">
        <h2>让每一次思考，都留下清晰的轨迹</h2>
        <p>整理提示词、追踪版本，并记录它们在不同模型中的真实表现</p>
      </div>
    </section>

    <section class="auth-form-side" aria-labelledby="auth-title">
      <div class="auth-form-wrap">
        <div class="auth-mobile-brand">
          <div class="brand-mark"><Icon name="trail" :size="20" /></div>
          <span>问迹</span>
        </div>
        <h1 id="auth-title">{{ registering ? '注册问迹' : '欢迎登录' }}</h1>
        <p class="auth-subtitle">
          {{ registering ? '从今天开始沉淀你的提示词资产。' : '继续整理、迭代和回顾你的 AI 工作。' }}
        </p>
        <p v-if="notice && !error" class="auth-notice" role="status">{{ notice }}</p>

        <form class="auth-form" :aria-busy="pending" @submit.prevent="submit" @input="clearError">
          <div class="auth-field">
            <label for="auth-username">用户名</label>
            <input
              id="auth-username"
              ref="usernameInput"
              v-model="username"
              name="username"
              autocomplete="username"
              placeholder="请输入用户名"
              :aria-invalid="invalidField === 'username' || undefined"
              :aria-describedby="invalidField === 'username' ? 'auth-error' : undefined"
              :readonly="pending"
              required
            />
          </div>

          <div class="auth-field">
            <label for="auth-password">密码</label>
            <div class="password-field">
              <input
                id="auth-password"
                v-model="password"
                name="password"
                :type="passwordVisible ? 'text' : 'password'"
                :autocomplete="registering ? 'new-password' : 'current-password'"
                placeholder="请输入密码"
                :aria-invalid="invalidField === 'password' || undefined"
                :aria-describedby="invalidField === 'password' ? 'auth-error' : undefined"
                :readonly="pending"
                required
              />
              <button
                type="button"
                :aria-label="passwordVisible ? '隐藏密码' : '显示密码'"
                :aria-controls="registering ? 'auth-password auth-confirmation' : 'auth-password'"
                @click="passwordVisible = !passwordVisible"
              >
                <Icon name="eye" />
                {{ passwordVisible ? '隐藏' : '显示' }}
              </button>
            </div>
          </div>

          <div v-if="registering" class="auth-field">
            <label for="auth-confirmation">确认密码</label>
            <input
              id="auth-confirmation"
              ref="confirmInput"
              v-model="confirmation"
              name="confirm_password"
              :type="passwordVisible ? 'text' : 'password'"
              autocomplete="new-password"
              placeholder="请再次输入密码"
              :aria-invalid="invalidField === 'confirmation' || undefined"
              :aria-describedby="invalidField === 'confirmation' ? 'auth-error' : undefined"
              :readonly="pending"
              required
            />
          </div>

          <p v-if="error" id="auth-error" class="login-error" role="alert"><Icon name="close" :size="15" />{{ error }}</p>
          <button class="auth-submit" type="submit" :disabled="pending">
            {{ pending ? `正在${action}…` : action }}
          </button>
        </form>

        <p class="auth-switch">
          {{ registering ? '已有账号？' : '还没有账号？' }}
          <a :href="alternatePath" @click="switchPage">{{ registering ? '去登录' : '去注册' }}</a>
        </p>
      </div>
    </section>
  </main>
</template>
