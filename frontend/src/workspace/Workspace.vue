<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { wenjiApi } from '../api/api.js'
import Icon from '../components/Icon.vue'
import Dropdown from '../components/Dropdown.vue'
import Modal from '../components/Modal.vue'
import Prompts from './Prompts.vue'
import Records from './Records.vue'
import Directory from './Directory.vue'
import Stats from './Stats.vue'
import { allPages, message } from './data.js'

const props = defineProps({ path: String, user: Object })
const emit = defineEmits(['navigate', 'signed-out'])
const section = computed(() => props.path.split('/')[1])
const id = computed(() => Number(props.path.split('/')[2]) || null)
const headerMeshPages = new Set(['/prompts', '/records', '/stats'])
const categoryActions = [{ action: 'manage', label: '管理分类' }]
const categories = ref([])
const tags = ref([])
const categoryFilter = ref('')
const categoryError = ref('')
const categorySaving = ref(false)
const uncategorized = ref(null)
const total = ref(null)
const account = ref(null)
const categoryInput = ref(null)
const categoryDraft = ref(null)
const managingCategories = ref(false)
const sidebarError = ref('')
const directoryRevision = ref(0)
const promptTab = ref('正文')
const toast = ref('')
let toastTimer
let directoryRequest = 0

function notify(value) {
  toast.value = value
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { toast.value = '' }, 3200)
}

async function reloadDirectory() {
  const request = ++directoryRequest
  const [categoryRows, tagRows, summaries] = await Promise.allSettled([
    allPages(wenjiApi.categories.list),
    allPages(wenjiApi.tags.list),
    Promise.all([
      wenjiApi.listPrompts({ page_size: 1 }),
      wenjiApi.listPrompts({ page_size: 1, uncategorized: true }),
    ]),
  ])
  if (request !== directoryRequest) return
  if (categoryRows.status === 'fulfilled') {
    categories.value = categoryRows.value
    if (typeof categoryFilter.value === 'number' && !categories.value.some(item => item.id === categoryFilter.value)) {
      categoryFilter.value = ''
    }
  }
  if (tagRows.status === 'fulfilled') tags.value = tagRows.value
  if (summaries.status === 'fulfilled') {
    total.value = summaries.value[0].total
    uncategorized.value = summaries.value[1].total
  }
  sidebarError.value = categoryRows.status === 'rejected' ? message(categoryRows.reason) : ''
}

function navigate(target) {
  account.value?.removeAttribute('open')
  if (target === '/prompts') promptTab.value = '正文'
  emit('navigate', target)
}

function selectCategory(value) {
  categoryFilter.value = value
  navigate('/prompts')
}

function showHistory(promptId) {
  promptTab.value = '历史版本'
  navigate('/prompts/' + promptId)
}

async function startCategory() {
  categoryDraft.value = ''
  categoryError.value = ''
  await nextTick()
  categoryInput.value?.focus()
}

async function addCategory() {
  const name = categoryDraft.value?.trim()
  if (!name || categorySaving.value) return
  categorySaving.value = true
  categoryError.value = ''
  try {
    await wenjiApi.categories.create({ name })
    categoryDraft.value = null
    await reloadDirectory()
    notify('分类已添加')
  } catch (error) {
    categoryError.value = message(error)
  } finally {
    categorySaving.value = false
  }
}

function directoryChanged() {
  directoryRevision.value++
  reloadDirectory()
}

async function signOut() {
  try {
    await wenjiApi.logout()
    emit('signed-out')
  } catch (error) {
    if (error.status === 401) emit('signed-out')
    else notify(message(error))
  }
}

onMounted(reloadDirectory)
onUnmounted(() => clearTimeout(toastTimer))
</script>

<template>
  <div class="app-shell" :class="{ 'prompt-list-shell': section === 'prompts' && !id }">
    <aside class="sidebar">
      <div class="brand"><div class="brand-mark"><Icon name="trail" :size="21" /></div><span>问迹</span></div>
      <nav class="main-nav" aria-label="主导航">
        <button class="nav-item" aria-label="我的提示词" :class="{ active: section === 'prompts' }" @click="selectCategory('')"><Icon name="grid" /><span>我的提示词</span></button>
        <button class="nav-item" aria-label="生成记录" :class="{ active: section === 'records' }" @click="navigate('/records')"><Icon name="file" /><span>生成记录</span></button>
        <button class="nav-item" aria-label="数据统计" :class="{ active: section === 'stats' }" @click="navigate('/stats')"><Icon name="chart" /><span>数据统计</span></button>
      </nav>
      <div class="category-heading">
        <span>我的分类</span>
        <div class="category-heading-actions">
          <button type="button" aria-label="新建分类" @click="startCategory"><Icon name="plus" :size="16" /></button>
          <Dropdown :options="categoryActions" label="分类更多操作" icon="more" icon-only @action="managingCategories = true" />
        </div>
      </div>
      <div class="category-list">
        <button :class="{ selected: categoryFilter === '' }" @click="selectCategory('')"><span><Icon name="folder" :size="17" />全部提示词</span><b>{{ total ?? '—' }}</b></button>
        <button v-for="category in categories" :key="category.id" :class="{ selected: categoryFilter === category.id }" @click="selectCategory(category.id)"><span><Icon name="folder" :size="17" />{{ category.name }}</span><b>{{ category.prompt_count }}</b></button>
        <div v-if="categoryDraft !== null" class="category-create-wrap">
          <form class="category-create-row" @submit.prevent="addCategory">
            <Icon name="folder" :size="17" />
            <input ref="categoryInput" v-model="categoryDraft" maxlength="40" placeholder="输入分类名称" aria-label="分类名称" :aria-invalid="Boolean(categoryError)" @input="categoryError = ''" @keydown.esc="!categorySaving && (categoryDraft = null)" />
            <div class="category-create-actions">
              <button :disabled="!categoryDraft.trim() || categorySaving" aria-label="确认新建分类"><Icon name="check" :size="14" /></button>
              <button type="button" :disabled="categorySaving" aria-label="取消新建分类" @click="categoryDraft = null"><Icon name="close" :size="14" /></button>
            </div>
          </form>
          <p v-if="categoryError" role="alert">{{ categoryError }}</p>
        </div>
        <button :class="{ selected: categoryFilter === 'none' }" @click="selectCategory('none')"><span><Icon name="folder" :size="17" />未分类</span><b>{{ uncategorized ?? '—' }}</b></button>
        <p v-if="sidebarError" class="sidebar-error">{{ sidebarError }} <button @click="reloadDirectory">重试</button></p>
      </div>
      <div class="sidebar-bottom">
        <button class="nav-item" aria-label="系统设置" :class="{ active: section === 'settings' }" @click="navigate('/settings')"><Icon name="settings" /><span>系统设置</span></button>
        <details ref="account" class="account-wrap">
          <summary class="account" aria-label="账户菜单"><div class="avatar">{{ user.username?.slice(0, 1) }}</div><div><strong>{{ user.username }}</strong><small>个人工作空间</small></div><Icon name="chevron" :size="16" /></summary>
          <div class="account-menu"><div><strong>{{ user.username }}</strong><span>当前登录账户</span></div><button @click="signOut"><Icon name="logout" :size="17" />退出登录</button></div>
        </details>
      </div>
    </aside>

    <main class="workspace" :class="{
      'prompt-list-workspace': section === 'prompts' && !id,
      'workspace-header-mesh': headerMeshPages.has(path),
    }">
      <Prompts v-if="section === 'prompts'" :id="id" :categories="categories" :tags="tags" :category="categoryFilter" :revision="directoryRevision" :initial-tab="promptTab" @navigate="navigate" @notify="notify" @changed="reloadDirectory" @directory-changed="directoryChanged" />
      <Records v-if="section === 'records'" :id="id" @navigate="navigate" @notify="notify" />
      <Stats v-if="section === 'stats'" @navigate="navigate" @history="showHistory" @all-prompts="selectCategory('')" />
      <Directory v-if="section === 'settings'" kind="models" @notify="notify" />
    </main>
    <Modal v-if="managingCategories" title="管理分类" form @close="managingCategories = false">
      <Directory kind="categories" compact @notify="notify" @changed="directoryChanged" />
    </Modal>
    <div v-if="toast" class="toast" role="status"><span><Icon name="check" :size="14" /></span>{{ toast }}</div>
  </div>
</template>
