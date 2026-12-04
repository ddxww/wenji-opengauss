<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { wenjiApi } from '../api/api.js'
import Icon from '../components/Icon.vue'
import LoadState from '../components/LoadState.vue'
import Modal from '../components/Modal.vue'
import Pagination from '../components/Pagination.vue'
import Dropdown from '../components/Dropdown.vue'
import TagPicker from '../components/TagPicker.vue'
import Records from './Records.vue'
import Directory from './Directory.vue'
import { allPages, dateLabel, message, sorts } from './data.js'

const props = defineProps({ id: Number, categories: Array, tags: Array, category: [Number, String], revision: Number, initialTab: String })
const emit = defineEmits(['navigate', 'notify', 'changed', 'directory-changed'])
const pageSize = 6
const results = ref(null)
const cardActions = [
  { action: 'copy', label: '创建副本' },
  { action: 'delete', label: '删除提示词' },
]
const page = ref(1)
const search = ref('')
const starred = ref(false)
const tagIds = ref([])
const sort = ref('updated_desc')
const sortOptions = Object.entries(sorts).map(([value, label]) => ({ value, label }))
const categoryOptions = computed(() => [
  { value: null, label: '未分类' },
  ...props.categories.map(item => ({ value: item.id, label: item.name })),
])
const tagOptions = computed(() => [
  ...props.tags.map(tag => ({ value: tag.id, label: tag.name, color: tag.color })),
  { action: 'tags', label: '管理标签' },
])
const tab = ref('正文')
const list = ref(null)
const detail = ref(null)
const loading = ref(true)
const error = ref('')
const revision = ref(0)
const favoriteRevision = ref(0)
const pendingFavorites = ref(new Set())
let keepListOnPageCorrection = false
const versions = ref([])
const selectedVersionId = ref(null)
const version = ref(null)
const versionsBusy = ref(false)
const versionsError = ref('')
const historyRevision = ref(0)
const versionCount = ref(null)
const modal = ref('')
const draft = ref(null)
const originalDraft = ref(null)
const busy = ref(false)
const formError = ref('')
const tagError = ref('')
const promptForm = ref(null)
const confirmPrompt = ref(null)
const restoreTarget = ref(null)
const entryVersion = ref(null)
const resultRevision = ref(0)
const linkedCount = ref(null)
const heading = computed(() => props.category === 'none' ? '未分类' : props.categories.find(item => item.id === props.category)?.name || '我的提示词')
const filtered = computed(() => Boolean(search.value.trim() || starred.value || tagIds.value.length || props.category))

watch(() => [search.value, starred.value, tagIds.value, sort.value, props.category], () => { page.value = 1 }, { flush: 'sync' })
watch(() => props.id, () => {
  tab.value = props.initialTab || '正文'
  modal.value = ''
  restoreTarget.value = null
  versionCount.value = null
  entryVersion.value = null
}, { immediate: true })

watch(() => [props.id, resultRevision.value], async ([id], _, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  linkedCount.value = null
  if (!id) return
  try {
    const data = await wenjiApi.listResults({ prompt_id: id, page_size: 1 })
    if (active) linkedCount.value = data.total
  } catch {
    // The records tab shows the request error and retry action.
  }
}, { immediate: true })

const promptView = computed(() => ({
  id: props.id,
  category: props.category,
  page: page.value,
  search: search.value,
  starred: starred.value,
  tags: tagIds.value,
  sort: sort.value,
}))

watch([promptView, () => props.revision, revision, favoriteRevision], async ([view, directory, update], [previousView, previousDirectory, previousUpdate], onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  const keepList = keepListOnPageCorrection || (
    !view.id && list.value && !loading.value && !error.value &&
    view === previousView && directory === previousDirectory && update === previousUpdate
  )
  keepListOnPageCorrection = false
  if (!keepList) {
    error.value = ''
    loading.value = true
  }
  try {
    if (view.id) {
      const data = await wenjiApi.getPrompt(view.id)
      if (active) detail.value = data
    } else {
      const params = { page: view.page, page_size: pageSize, sort: view.sort }
      if (view.search.trim()) params.q = view.search.trim()
      if (view.starred) params.is_favorite = true
      if (view.tags.length) params.tag_ids = view.tags
      if (view.category === 'none') params.uncategorized = true
      else if (view.category) params.category_id = view.category
      const data = await wenjiApi.listPrompts(params)
      if (!active) return
      const lastPage = Math.max(1, Math.ceil(data.total / pageSize))
      if (view.page > lastPage) {
        keepListOnPageCorrection = Boolean(keepList)
        page.value = lastPage
      } else {
        list.value = data
        if (view !== previousView && results.value) results.value.scrollTop = 0
      }
    }
  } catch (failure) {
    if (active) {
      if (keepList) emit('notify', message(failure))
      else error.value = message(failure)
    }
  } finally {
    if (active) loading.value = false
  }
}, { immediate: true })

watch(() => [props.id, tab.value, detail.value?.current_version?.id, historyRevision.value], async ([id, activeTab], _, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  versions.value = []
  selectedVersionId.value = null
  versionsBusy.value = false
  versionsError.value = ''
  if (!id || detail.value?.id !== id) return
  if (activeTab !== '历史版本') {
    try {
      const { total } = await wenjiApi.listVersions(id, { page: 1, page_size: 1 })
      if (active) versionCount.value = total
    } catch {
      // The history tab can retry the versions request.
    }
    return
  }
  versionsBusy.value = true
  try {
    const data = await allPages(params => wenjiApi.listVersions(id, params))
    if (active) {
      versions.value = data
      versionCount.value = data.length
      selectedVersionId.value = data.find(item => item.is_current)?.id ?? data[0]?.id ?? null
    }
  } catch (failure) {
    if (active) versionsError.value = message(failure)
  } finally {
    if (active) versionsBusy.value = false
  }
}, { immediate: true })

watch(() => [props.id, selectedVersionId.value], async ([id, versionId], _, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  version.value = null
  if (!id || !versionId) return
  try {
    const data = await wenjiApi.getVersion(id, versionId)
    if (active) version.value = data
  } catch (failure) {
    if (active) emit('notify', message(failure))
  }
})

function reload() { revision.value++ }
function close() { modal.value = ''; restoreTarget.value = null; formError.value = ''; tagError.value = '' }
function clearFilters() {
  search.value = ''
  starred.value = false
  tagIds.value = []
  sort.value = 'updated_desc'
}

function toggleTag(id) {
  tagIds.value = tagIds.value.includes(id) ? tagIds.value.filter(tag => tag !== id) : [...tagIds.value, id]
}

function openForm(mode, data) {
  originalDraft.value = data ?? null
  draft.value = {
    title: data ? data.title + (mode === 'copy' ? ' 副本' : '') : '',
    description: data?.description ?? '',
    category_id: data ? (data.category?.id ?? null) : typeof props.category === 'number' ? props.category : null,
    tag_ids: data?.tags.map(tag => tag.id) ?? [],
    content: data?.current_version.content ?? '',
    note: '',
  }
  if (mode === 'copy') draft.value.title = [...data.title].slice(0, 97).join('') + ' 副本'
  formError.value = ''
  tagError.value = ''
  modal.value = mode
}

async function copy(text, prompt) {
  try {
    const content = prompt ? (await wenjiApi.getPrompt(prompt.id)).current_version.content : text
    await navigator.clipboard.writeText(content)
    emit('notify', '已复制提示词正文')
  } catch (failure) {
    emit('notify', '复制失败：' + message(failure))
  }
}

async function toggleStar(prompt) {
  const { id, is_favorite } = prompt
  if (busy.value || pendingFavorites.value.has(id)) return
  pendingFavorites.value.add(id)
  try {
    const result = await wenjiApi.setFavorite(id, !is_favorite)
    const favorite = { is_favorite: result.is_favorite, favorited_at: result.favorited_at }
    const listed = list.value?.items.find(item => item.id === id)
    if (listed) Object.assign(listed, favorite)
    if (detail.value?.id === id) Object.assign(detail.value, favorite)

    if (loading.value) reload()
    else if (!props.id && starred.value) favoriteRevision.value++
  } catch (failure) {
    emit('notify', message(failure))
  } finally {
    pendingFavorites.value.delete(id)
  }
}

async function duplicate(prompt) {
  try {
    openForm('copy', prompt.current_version ? prompt : await wenjiApi.getPrompt(prompt.id))
  } catch (failure) {
    emit('notify', message(failure))
  }
}

function deletePrompt(prompt) {
  confirmPrompt.value = prompt
  formError.value = ''
  modal.value = 'delete'
}

function confirmRestore() {
  const current = detail.value.current_version
  restoreTarget.value = {
    promptId: detail.value.id,
    currentId: current.id,
    baseVersionNo: current.version_no,
    source: version.value,
  }
  formError.value = ''
  modal.value = 'restore'
}

async function restoreVersion() {
  if (busy.value || !restoreTarget.value) return
  const target = restoreTarget.value
  busy.value = true
  formError.value = ''
  try {
    const restored = await wenjiApi.restoreVersion(target.promptId, target.source.id, { base_version_no: target.baseVersionNo })
    if (restoreTarget.value !== target) return
    const current = restored?.current_version
    if (restored?.id !== target.promptId || !current?.id || current.id === target.currentId || current.id === target.source.id
        || current.version_no !== target.baseVersionNo + 1 || current.content !== target.source.content
        || current.change_note !== `恢复自 V${target.source.version_no}` || current.is_current !== true) {
      close()
      reload()
      historyRevision.value++
      emit('notify', '接口未返回正确的新版本，已刷新历史，请核对恢复结果。')
      return
    }
    detail.value = restored
    close()
    emit('notify', `已将 V${target.source.version_no} 恢复为 V${current.version_no}。`)
  } catch (failure) {
    if (restoreTarget.value !== target) return
    if (failure.code === 'VERSION_UNCHANGED') {
      close()
      emit('notify', '所选正文与当前版本一致，无需恢复。')
    } else if (failure.code === 'VERSION_CONFLICT') {
      close()
      reload()
      emit('notify', '当前版本已更新，请查看最新历史后重新确认恢复。')
    } else {
      formError.value = message(failure)
    }
  } finally {
    busy.value = false
  }
}

async function runAction(action, success, { directory = false, listPage = false } = {}) {
  if (busy.value) return
  busy.value = true
  formError.value = ''
  tagError.value = ''
  try {
    await action()
    close()
    if (listPage) emit('navigate', '/prompts')
    if (directory) emit('changed')
    reload()
    emit('notify', success)
  } catch (failure) {
    const issues = failure.errors ?? []
    const isTagIssue = issue => /^tag_ids(?:$|\.|\[)/.test(issue.field)
    const tagsIssue = promptForm.value && issues.find(isTagIssue)
    if (tagsIssue) {
      tagError.value = tagsIssue.reason
      formError.value = issues.find(issue => !isTagIssue(issue))?.reason || ''
      await nextTick()
      promptForm.value?.querySelector('.tag-picker [role="alert"]')?.scrollIntoView({ block: 'nearest' })
    } else {
      formError.value = failure.code === 'VERSION_CONFLICT' ? '版本已更新。请先复制这次输入，然后重新打开编辑。' : message(failure)
    }
  } finally {
    busy.value = false
  }
}

function save() {
  const { title, description, category_id, tag_ids, content, note } = draft.value
  if (!title.trim() || !content.trim()) { formError.value = '请填写标题和正文。'; return }
  const payload = { title: title.trim(), description, category_id, tag_ids, content }
  if (modal.value !== 'edit') {
    runAction(() => wenjiApi.createPrompt(payload), '提示词已创建', { directory: true, listPage: true })
    page.value = 1
    return
  }
  const original = originalDraft.value
  const patch = {}
  if (payload.title !== original.title) patch.title = payload.title
  if (description !== original.description) patch.description = description
  if (category_id !== (original.category?.id ?? null)) patch.category_id = category_id
  if (tag_ids.length !== original.tags.length || tag_ids.some(id => !original.tags.some(tag => tag.id === id))) patch.tag_ids = tag_ids
  if (content !== original.current_version.content) {
    patch.content = content
    patch.base_version_no = original.current_version.version_no
    if (note.trim()) patch.change_note = note
  }
  if (!Object.keys(patch).length) { close(); return }
  runAction(() => wenjiApi.updatePrompt(original.id, patch), '提示词已保存', { directory: true })
}

function openRecord(versionId) { entryVersion.value = { id: versionId } }
</script>

<template>
  <template v-if="!id">
    <div class="prompt-workbench">
      <header class="page-header">
        <div><h1>{{ heading }}</h1><p class="subtitle">整理、迭代并沉淀你的每一个好想法。</p></div>
        <button class="primary-button" aria-label="新建提示词" @click="openForm('create')"><Icon name="plus" /><span class="compact-action">新建提示词</span></button>
      </header>
      <section class="toolbar">
        <div class="view-tabs">
          <button :class="{ active: !starred }" @click="starred = false">全部</button>
          <button :class="{ active: starred }" @click="starred = true"><Icon name="star" :size="16" :filled="starred" />星标</button>
        </div>
        <div class="tools">
          <label class="search-box"><Icon name="search" /><input v-model="search" maxlength="100" placeholder="搜索标题、描述或正文..." aria-label="搜索提示词" /><button v-if="search" aria-label="清空搜索" @click="search = ''"><Icon name="close" :size="15" /></button></label>
          <Dropdown v-model="tagIds" :options="tagOptions" label="标签筛选" placeholder="标签筛选" icon="tag" heading="按标签筛选" @action="modal = 'tags'" />
          <Dropdown v-model="sort" :options="sortOptions" label="排序" icon="sort" />
        </div>
      </section>
      <div v-if="search || tagIds.length" class="active-filters">
        <span>当前筛选</span>
        <button v-for="tag in tags.filter(item => tagIds.includes(item.id))" :key="tag.id" @click="toggleTag(tag.id)">标签：{{ tag.name }}<Icon name="close" :size="13" /></button>
        <button v-if="search" @click="search = ''">关键词：{{ search }}<Icon name="close" :size="13" /></button>
        <button class="clear" @click="clearFilters">清空筛选</button>
      </div>
      <div class="result-meta"><span>共 <strong>{{ list?.total ?? '—' }}</strong> 条提示词</span><span>内容更新会自动保存为新版本</span></div>
      <div ref="results" class="prompt-results" role="region" aria-label="提示词列表" tabindex="0">
        <LoadState :loading="loading" :error="error" @retry="reload">
          <section v-if="list?.items.length" class="prompt-grid">
            <article v-for="(prompt, index) in list.items" :key="prompt.id" class="prompt-card" :class="'card-tone-' + (index % 6)" @click="emit('navigate', '/prompts/' + prompt.id)">
              <div class="card-topline"><span class="category-pill">{{ prompt.category?.name ?? '未分类' }}</span>
                <div class="card-actions">
                  <button :class="{ starred: prompt.is_favorite }" :aria-label="prompt.is_favorite ? '取消星标' : '添加星标'" :aria-pressed="prompt.is_favorite" :aria-disabled="busy || pendingFavorites.has(prompt.id)" @click.stop="toggleStar(prompt)"><Icon name="star" :filled="prompt.is_favorite" /></button>
                  <Dropdown :options="cardActions" label="更多操作" icon="more" icon-only @click.stop @action="$event === 'copy' ? duplicate(prompt) : deletePrompt(prompt)" />
                </div>
              </div>
              <h2><a :href="'/prompts/' + prompt.id" @click.prevent.stop="emit('navigate', '/prompts/' + prompt.id)">{{ prompt.title }}</a></h2>
              <p v-if="prompt.description" class="card-description">{{ prompt.description }}</p>
              <div class="prompt-preview">{{ prompt.content_preview }}</div>
              <div v-if="prompt.tags.length" class="tag-row"><span v-for="tag in prompt.tags" :key="tag.id" class="prompt-tag">{{ tag.name }}</span></div>
              <div class="card-footer"><div class="version"><span>V{{ prompt.latest_version.version_no }}</span><Icon name="clock" :size="14" />{{ dateLabel(prompt.updated_at) }}</div><button class="copy-button" aria-label="复制提示词" @click.stop="copy('', prompt)"><Icon name="copy" :size="16" />复制</button></div>
            </article>
          </section>
          <section v-else class="empty-state"><div><Icon :name="filtered ? 'search' : 'file'" :size="25" /></div><h2>{{ filtered ? '没有找到相关提示词' : '还没有提示词' }}</h2><p>{{ filtered ? '试试调整关键词或筛选条件。' : '创建第一条提示词，开始记录你的想法。' }}</p><button v-if="!filtered" @click="openForm('create')">新建提示词</button></section>
        </LoadState>
      </div>
      <Pagination v-if="!error" :page="page" :size="pageSize" :total="list?.total ?? 0" @change="page = $event" />
    </div>
  </template>

  <template v-else>
    <button class="back-button" @click="emit('navigate', '/prompts')"><Icon name="chevron" :size="17" />我的提示词</button>
    <LoadState :loading="loading" :error="error" @retry="reload">
      <template v-if="detail">
        <header class="detail-header">
          <div class="detail-title"><div><h1>{{ detail.title }}</h1><p>{{ detail.description }}</p><div class="tag-row"><span v-for="tag in detail.tags" :key="tag.id" class="prompt-tag">{{ tag.name }}</span></div></div></div>
          <div class="detail-actions">
            <button class="round-action" :class="{ starred: detail.is_favorite }" :aria-label="detail.is_favorite ? '取消星标' : '添加星标'" :aria-pressed="detail.is_favorite" :aria-disabled="busy || pendingFavorites.has(detail.id)" @click="toggleStar(detail)"><Icon name="star" :filled="detail.is_favorite" /></button>
            <button class="primary-button" @click="openForm('edit', detail)">编辑提示词</button>
          </div>
        </header>
        <div class="detail-tabs"><button v-for="item in ['正文', '历史版本', '生成记录']" :key="item" :class="{ active: item === tab }" @click="tab = item">{{ item }}<span v-if="item === '历史版本' && versionCount !== null">{{ versionCount }}</span><span v-if="item === '生成记录' && linkedCount !== null">{{ linkedCount }}</span></button></div>
        <section v-if="tab === '正文'" class="detail-layout">
          <article class="document-card"><div class="document-head"><div><span>当前正文</span><b>V{{ detail.current_version.version_no }}</b></div><button @click="copy(detail.current_version.content)"><Icon name="copy" :size="16" />复制</button></div><div class="document-body"><p class="pre-wrap">{{ detail.current_version.content }}</p></div></article>
          <aside class="info-card"><h3>提示词信息</h3><dl><div><dt>当前版本</dt><dd>V{{ detail.current_version.version_no }}</dd></div><div><dt>创建时间</dt><dd>{{ dateLabel(detail.created_at) }}</dd></div><div><dt>最近更新</dt><dd>{{ dateLabel(detail.updated_at) }}</dd></div><div><dt>所属分类</dt><dd>{{ detail.category?.name ?? '未分类' }}</dd></div></dl><button @click="openRecord(detail.current_version.id)"><Icon name="plus" />登记生成结果</button></aside>
        </section>
        <LoadState v-if="tab === '历史版本'" :loading="versionsBusy" :error="versionsError" :empty="!versions.length ? '暂无历史版本。' : ''" @retry="historyRevision++">
          <section class="history-layout">
            <div class="version-list"><button v-for="item in versions" :key="item.id" :class="{ active: item.id === selectedVersionId }" @click="selectedVersionId = item.id"><span>V{{ item.version_no }}</span><div><strong>{{ item.change_note || '未填写修改说明' }}</strong><small>{{ dateLabel(item.created_at) }}</small></div><b v-if="item.is_current">当前</b></button></div>
            <article v-if="version" class="history-preview">
              <div class="document-head"><div><span>版本正文</span><b>V{{ version.version_no }}</b></div><div><button @click="openRecord(version.id)"><Icon name="plus" :size="15" />登记结果</button><button @click="copy(version.content)"><Icon name="copy" :size="15" />复制</button><button v-if="!version.is_current" @click="confirmRestore">恢复此版本</button></div></div>
              <div class="document-body"><p class="pre-wrap">{{ version.content }}</p><h3>本次修改说明</h3><p>{{ version.change_note || '未填写修改说明' }}</p></div>
            </article>
          </section>
        </LoadState>
        <Records v-if="tab === '生成记录' || entryVersion" :prompt="detail" :form-only="tab !== '生成记录'" :entry-version="entryVersion" :revision="resultRevision" @processed="entryVersion = null" @navigate="emit('navigate', $event)" @notify="emit('notify', $event)" @changed="resultRevision++" />
      </template>
    </LoadState>
  </template>

  <Modal v-if="['create', 'copy', 'edit'].includes(modal)" :title="modal === 'edit' ? '编辑提示词' : '新建提示词'" :class="{ 'new-prompt-dialog': modal !== 'edit' }" :form="modal === 'edit'" :busy="busy" @close="close">
    <form ref="promptForm" @submit.prevent="save">
      <div class="modal-form-scroll">
        <label>提示词标题 <em>*</em><input v-model="draft.title" required maxlength="100" autofocus placeholder="例如：用户访谈总结助手" /></label>
        <label>简短描述<textarea v-model="draft.description" maxlength="2000" rows="2" placeholder="说明这条提示词适合处理什么任务" /></label>
        <label>提示词正文 <em>*</em><textarea v-model="draft.content" maxlength="50000" rows="6" required placeholder="输入提示词完整正文..." /></label>
        <Dropdown v-model="draft.category_id" :options="categoryOptions" label="所属分类" field />
        <TagPicker v-model="draft.tag_ids" :tags="tags" :initial-tags="originalDraft?.tags" :disabled="busy" :error="tagError" @update:model-value="tagError = ''" />
        <label v-if="modal === 'edit'">本次修改说明<textarea v-model="draft.note" maxlength="500" rows="2" placeholder="选填，仅在正文变化并创建新版本时记录" /></label>
        <div class="form-note"><Icon name="spark" :size="16" />{{ modal === 'edit' ? '仅修改基本信息不会创建新版本' : '保存后将自动创建初始版本 V1' }}</div>
      </div>
      <p v-if="formError" class="inline-form-error prompt-save-error" role="alert">{{ formError }}</p>
      <div class="modal-actions"><button type="button" :disabled="busy" @click="close">取消</button><button :disabled="busy" type="submit">{{ busy ? '正在保存…' : modal === 'edit' ? '保存修改' : '创建提示词' }}</button></div>
    </form>
  </Modal>
  <Modal v-if="modal === 'delete' || modal === 'restore'" :title="modal === 'delete' ? '删除提示词' : '恢复历史版本'" :busy="busy" @close="close">
    <form @submit.prevent="modal === 'delete' ? runAction(() => wenjiApi.deletePrompt(confirmPrompt.id), '提示词已删除', { directory: true }) : restoreVersion()">
      <div class="modal-form-scroll"><p>{{ modal === 'delete' ? '确认删除「' + confirmPrompt.title + '」？' : '将 V' + restoreTarget.source.version_no + ' 的正文保存为一个新版本？' }}</p><p v-if="formError" class="form-error" role="alert">{{ formError }}</p></div>
      <div class="modal-actions"><button type="button" :disabled="busy" @click="close">取消</button><button type="submit" :disabled="busy">确认</button></div>
    </form>
  </Modal>
  <Modal v-if="modal === 'tags'" title="管理标签" form @close="close">
    <Directory kind="tags" compact @notify="emit('notify', $event)" @changed="emit('directory-changed')" />
  </Modal>
</template>

<style scoped>
.prompt-save-error { margin: 8px 0 0; }
</style>
