<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { wenjiApi } from '../api/api.js'
import Dropdown from '../components/Dropdown.vue'

const selectedPrompt = defineModel('selectedPrompt', { type: Object, default: null })
const allPrompts = { value: '', label: '全部提示词' }
const pageSize = 20
const rows = ref([])
const page = ref(0)
const hasMore = ref(false)
const loading = ref(false)
const failed = ref(false)
const options = computed(() => [allPrompts, ...rows.value])
let keyword = null
let timer
let request

function cancelSearch() {
  clearTimeout(timer)
  request?.abort()
  request = null
}

function search(term) {
  if (term === keyword) return
  cancelSearch()
  keyword = term
  rows.value = []
  page.value = 0
  hasMore.value = false
  failed.value = false
  loading.value = term !== null
  if (term !== null) timer = setTimeout(loadNextPage, term ? 250 : 0)
}

async function loadNextPage() {
  if (request || keyword === null) return
  const controller = new AbortController()
  request = controller
  loading.value = true
  failed.value = false
  const nextPage = page.value + 1
  try {
    const params = { page: nextPage, page_size: pageSize }
    if (keyword) params.q = keyword
    const { items, total } = await wenjiApi.listPrompts(params, { signal: controller.signal })
    if (controller.signal.aborted) return

    const byId = new Map(rows.value.map(option => [option.value, option]))
    for (const item of items) byId.set(item.id, { value: item.id, label: item.title })
    rows.value = [...byId.values()]
    page.value = nextPage
    hasMore.value = items.length > 0 && nextPage * pageSize < total
  } catch {
    if (!controller.signal.aborted) failed.value = true
  } finally {
    if (request === controller) {
      request = null
      loading.value = false
    }
  }
}

function choose(value) {
  const option = rows.value.find(option => option.value === value)
  selectedPrompt.value = option ? { id: option.value, title: option.label } : null
}

function loadMore() {
  if (!loading.value && (failed.value || hasMore.value)) loadNextPage()
}

onBeforeUnmount(cancelSearch)
</script>

<template>
  <Dropdown
    :model-value="selectedPrompt?.id ?? ''"
    :options="options"
    :placeholder="selectedPrompt?.title || allPrompts.label"
    label="关联提示词"
    search-placeholder="搜索提示词关键词"
    remote-search
    @search="search"
    @update:model-value="choose"
  >
    <template #footer>
      <p v-if="page === 0 && loading" class="filter-message" role="status">正在加载提示词…</p>
      <p v-else-if="!failed && !rows.length" class="filter-message" role="status">没有匹配的提示词</p>
      <button
        v-if="failed || hasMore || page > 1"
        type="button"
        class="filter-more"
        :aria-disabled="loading || (!failed && !hasMore)"
        @click="loadMore"
      >
        {{ failed ? '加载失败，点击重试' : loading ? '正在加载…' : hasMore ? '加载更多提示词' : '已加载全部提示词' }}
      </button>
    </template>
  </Dropdown>
</template>

<style scoped>
.filter-message,
.filter-more {
  margin: 0;
  padding: 8px 16px;
  color: var(--text-secondary);
  font-size: var(--type-meta-size);
  line-height: var(--type-meta-line);
}

.filter-more {
  display: block;
  width: 100%;
  border-block-start: 1px solid #e9edf0;
  background: #fff;
  text-align: center;
}

.filter-more:not([aria-disabled='true']):hover { background: #f3f5f6; }
.filter-more[aria-disabled='true'] { cursor: default; }
</style>
