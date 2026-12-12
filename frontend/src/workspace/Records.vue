<script setup>
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue'
import { wenjiApi } from '../api/api.js'
import Icon from '../components/Icon.vue'
import Dropdown from '../components/Dropdown.vue'
import DatePicker from '../components/DatePicker.vue'
import Modal from '../components/Modal.vue'
import LoadState from '../components/LoadState.vue'
import Pagination from '../components/Pagination.vue'
import OutputText from '../components/OutputText.vue'
import RecordMenu from '../components/RecordMenu.vue'
import PromptFilter from './PromptFilter.vue'
import { allPages, dateLabel, message, ratingLabel } from './data.js'

const props = defineProps({ id: Number, prompt: Object, revision: Number, formOnly: Boolean, entryVersion: Object })
const emit = defineEmits(['navigate', 'notify', 'changed', 'processed'])
const page = ref(1)
const size = 12
const query = ref('')
const selectedPrompt = ref(null)
const promptId = computed(() => selectedPrompt.value?.id ?? '')
const modelId = ref('')
const period = ref({ start: '', end: '' })
const generationTimeLabel = useId()
const promptOptions = ref([])
const modelOptions = ref([])
const versions = ref([])
const response = ref(null)
const detail = ref(null)
const saving = ref(false)
const loading = ref(false)
const error = ref('')
const optionError = ref('')
const formError = ref('')
const choicesError = ref('')
const choicesBusy = ref(false)
const versionBusy = ref(false)
const versionError = ref('')
const generationTimePattern = /^(?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9])?$/
const revision = ref(0)
const editor = ref(null)
let pendingEdit = null
const deleteTarget = ref(null)
const addingModel = ref(null)
const editing = computed(() => Boolean(editor.value?.id))
const dateError = computed(() => period.value.start && period.value.end && period.value.end < period.value.start ? '结束日期不能早于开始日期。' : '')
const availableModels = computed(() => modelOptions.value.filter(item => item.is_active || item.id === editor.value?.original_model_id))
const promptChoices = computed(() => (props.prompt && !promptOptions.value.length ? [props.prompt] : promptOptions.value)
  .map(item => ({ value: item.id, label: item.title })))
const modelChoices = computed(() => modelOptions.value.map(item => ({ value: item.id, label: item.name })))
const versionChoices = computed(() => [{ value: '', label: '请选择' }, ...versions.value
  .map(item => ({ value: item.id, label: 'V' + item.version_no }))])
const enabledModels = computed(() => [{ value: '', label: '请选择' }, ...availableModels.value
  .map(item => ({ value: item.id, label: item.name }))])

watch(() => [query.value, promptId.value, modelId.value, period.value, props.prompt?.id], () => { page.value = 1 }, { flush: 'sync' })

function endOfDay(day) {
  return new Date(Date.parse(day + 'T00:00:00+08:00') + 86400000).toISOString()
}

watch(() => [props.id, props.prompt?.id, props.formOnly, props.revision, revision.value, page.value, query.value, promptId.value, modelId.value, period.value], async (_, __, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  if (props.formOnly || dateError.value) { loading.value = false; return }
  error.value = ''
  loading.value = true
  try {
    if (props.id) {
      const data = await wenjiApi.getResult(props.id)
      if (active) detail.value = data
    } else {
      const params = { page: page.value, page_size: size }
      if (query.value.trim()) params.q = query.value.trim()
      if (props.prompt || promptId.value) params.prompt_id = props.prompt?.id ?? promptId.value
      if (modelId.value) params.model_id = modelId.value
      if (period.value.start) params.generated_from = period.value.start + 'T00:00:00+08:00'
      if (period.value.end) params.generated_before = endOfDay(period.value.end)
      const data = await wenjiApi.listResults(params)
      if (!active) return
      const last = Math.max(1, Math.ceil(data.total / size))
      if (page.value > last) page.value = last
      else response.value = data
    }
  } catch (failure) {
    if (active) error.value = message(failure)
  } finally {
    if (active) loading.value = false
  }
}, { immediate: true })

async function loadChoices() {
  choicesBusy.value = true
  choicesError.value = ''
  try {
    const [prompts, models] = await Promise.all([
      props.prompt ? Promise.resolve([props.prompt]) : allPages(wenjiApi.listPrompts),
      allPages(wenjiApi.models.list),
    ])
    promptOptions.value = prompts
    modelOptions.value = models
  } catch (failure) {
    choicesError.value = message(failure)
  } finally {
    choicesBusy.value = false
  }
}

async function loadFilterModels() {
  optionError.value = ''
  try {
    modelOptions.value = await allPages(wenjiApi.models.list)
  } catch (failure) {
    optionError.value = message(failure)
  }
}

if (!props.formOnly && !props.prompt && !props.id) loadFilterModels()

watch(() => editor.value?.prompt_id, async (id, _, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  versions.value = []
  versionError.value = ''
  versionBusy.value = Boolean(id)
  if (!id) return
  try {
    const data = await allPages(params => wenjiApi.listVersions(id, params))
    if (!active) return
    versions.value = data
    if (!data.some(item => item.id === editor.value.version_id)) editor.value.version_id = data[0]?.id ?? ''
  } catch (failure) {
    if (active) versionError.value = message(failure)
  } finally {
    if (active) versionBusy.value = false
  }
})

function openForm(record, entryVersion) {
  pendingEdit = null
  formError.value = ''
  editor.value = {
    id: record?.id,
    title: record?.title ?? '',
    prompt_id: record?.prompt.id ?? props.prompt?.id ?? promptId.value,
    version_id: record?.version.id ?? entryVersion ?? props.prompt?.current_version?.id ?? '',
    model_id: record?.model.id ?? modelId.value,
    original_model_id: record?.model.id,
    input_text: record?.input_text ?? '',
    output_text: record?.output_text ?? '',
    remark: record?.remark ?? '',
    suggestion: record?.suggestion ?? '',
    rating: record?.rating ?? null,
    generated_at: record?.generated_at ? new Date(Date.parse(record.generated_at) + 8 * 3600000).toISOString().slice(0, 19) : '',
    prior_time: record?.generated_at ? new Date(Date.parse(record.generated_at) + 8 * 3600000).toISOString().slice(0, 19) : '',
  }
  loadChoices()
}

watch(() => props.entryVersion, entry => {
  if (entry && !editor.value) openForm(null, entry.id)
}, { immediate: true })

watch(() => [props.id, props.prompt?.id], () => {
  pendingEdit = null
  editor.value = null
  deleteTarget.value = null
})

onBeforeUnmount(() => { pendingEdit = null })

async function editFromCard(item) {
  const request = Symbol()
  pendingEdit = request
  try {
    const record = await wenjiApi.getResult(item.id)
    if (pendingEdit === request) openForm(record)
  } catch (failure) {
    if (pendingEdit === request) {
      pendingEdit = null
      emit('notify', message(failure))
    }
  }
}

function confirmDelete(item) {
  pendingEdit = null
  formError.value = ''
  deleteTarget.value = item
}

function closeEditor() {
  editor.value = null
  emit('processed')
}

function choosePrompt() {
  editor.value.version_id = ''
}

function chooseGenerationDate(day) {
  const time = editor.value.generated_at.slice(11) || '00:00:00'
  editor.value.generated_at = day ? `${day}T${time}` : ''
}

function changeGenerationTime(event) {
  editor.value.generated_at = `${editor.value.generated_at.slice(0, 10)}T${event.target.value}`
}

async function save() {
  if (!editor.value || saving.value || choicesBusy.value || versionBusy.value || choicesError.value || versionError.value) return
  formError.value = ''
  const { id, title, prompt_id, version_id, model_id, input_text, output_text, remark, suggestion, rating, generated_at, prior_time } = editor.value
  if (!prompt_id) { formError.value = '请选择关联提示词。'; return }
  if (!versions.value.some(item => item.id === version_id)) { formError.value = '请选择实际使用的版本。'; return }
  if (!availableModels.value.some(item => item.id === model_id)) { formError.value = '请选择可用的 AI 模型。'; return }
  if (generated_at && !generationTimePattern.test(generated_at.slice(11))) { formError.value = '请输入有效的生成时刻，格式为 HH:mm 或 HH:mm:ss。'; return }
  if (!input_text.trim()) { formError.value = '请填写实际输入内容。'; return }
  if (!output_text.trim() && !remark.trim() && rating === null) { formError.value = '完整输出、评分和备注至少填写一项。'; return }
  const payload = { title, version_id, model_id, input_text, output_text, remark, suggestion: suggestion.trim() ? suggestion : null, rating }
  if (generated_at && generated_at !== prior_time) payload.generated_at = generated_at + (generated_at.length === 16 ? ':00' : '') + '+08:00'
  saving.value = true
  try {
    const saved = id ? await wenjiApi.updateResult(id, payload) : await wenjiApi.createResult(payload)
    if (!Number.isInteger(saved?.id) || saved.id <= 0 || (id && saved.id !== id)) {
      formError.value = '接口未返回有效的记录编号，请到列表确认保存结果。'
      return
    }
    closeEditor()
    if (!id) page.value = 1
    revision.value++
    emit('changed')
    emit('notify', id ? '记录已更新' : '生成结果已登记')
  } catch (failure) {
    formError.value = '保存失败。' + message(failure)
  } finally {
    saving.value = false
  }
}

async function remove() {
  if (saving.value) return
  saving.value = true
  formError.value = ''
  try {
    await wenjiApi.deleteResult(deleteTarget.value.id)
    deleteTarget.value = null
    if (props.id) emit('navigate', '/records')
    else revision.value++
    emit('changed')
    emit('notify', '生成记录已删除')
  } catch (failure) {
    formError.value = message(failure)
  } finally {
    saving.value = false
  }
}

async function addModel() {
  const { name, provider } = addingModel.value
  if (!name.trim() || !provider.trim() || saving.value) return
  saving.value = true
  formError.value = ''
  try {
    const model = await wenjiApi.models.create({ name: name.trim(), provider: provider.trim(), is_active: true })
    modelOptions.value = [...modelOptions.value, model]
    editor.value.model_id = model.id
    addingModel.value = null
  } catch (failure) {
    formError.value = message(failure)
  } finally {
    saving.value = false
  }
}

async function copy(text, label) {
  try {
    await navigator.clipboard.writeText(text)
    emit('notify', '已复制' + label)
  } catch (failure) {
    emit('notify', '复制失败：' + message(failure))
  }
}
</script>

<template>
  <template v-if="!formOnly && !id">
    <header v-if="!prompt" class="page-header"><div><h1>生成记录</h1><p class="subtitle">集中回顾不同提示词版本在各个模型中的实际表现。</p></div><button class="primary-button" aria-label="登记结果" @click="openForm()"><Icon name="plus" /><span class="compact-action">登记结果</span></button></header>
    <div v-else class="section-action"><div><h2>关联生成记录</h2><p>展示当前提示词全部版本的生成记录。</p></div><button class="primary-button" @click="openForm()"><Icon name="plus" />登记结果</button></div>
    <section v-if="!prompt" class="toolbar records-toolbar">
      <label class="search-box"><Icon name="search" /><input v-model="query" maxlength="100" placeholder="搜索结果标题、输入或输出..." aria-label="搜索生成记录" /></label>
      <div class="tools">
        <PromptFilter v-model:selected-prompt="selectedPrompt" />
        <Dropdown v-model="modelId" :options="[{ value: '', label: '全部模型' }, ...modelChoices]" label="模型" />
        <DatePicker v-model="period" label="生成时间" range />
      </div>
    </section>
    <p v-if="optionError && !prompt" class="form-error">模型筛选选项加载失败。<button type="button" @click="loadFilterModels">重试</button></p>
    <div v-if="!prompt" class="result-meta"><span>共 <strong>{{ response?.total ?? '—' }}</strong> 条生成记录</span><span>按最近生成时间排列</span></div>
    <LoadState :loading="loading && !dateError" :error="dateError || error" :empty="!response?.items.length ? '暂无生成记录。' : ''" @retry="revision++">
      <section :class="prompt ? 'detail-records' : 'records-list'">
        <article v-for="item in response.items" :key="item.id" class="record-row" @click="emit('navigate', '/records/' + item.id)">
          <div class="record-model"><Icon name="file" :size="19" /></div>
          <div class="record-main">
            <h2><a :href="'/records/' + item.id" @click.prevent.stop="emit('navigate', '/records/' + item.id)">{{ item.title }}</a></h2>
            <p>{{ item.output_preview || item.remark_preview || '未保存完整输出' }}</p><div class="record-meta"><span>{{ item.prompt.title }}</span><b>V{{ item.version.version_no }}</b><span>{{ item.model.name }}</span><span><Icon name="clock" :size="13" />{{ dateLabel(item.generated_at, true) }}</span></div>
          </div>
          <div class="record-actions">
            <span class="rating-badge" :class="{ unrated: item.rating == null, zero: item.rating === 0 }"><Icon name="star" :size="13" :filled="item.rating > 0" />{{ ratingLabel(item.rating) }}</span>
            <RecordMenu @edit="editFromCard(item)" @remove="confirmDelete(item)" />
          </div>
        </article>
      </section>
      <Pagination :page="page" :size="size" :total="response?.total ?? 0" @change="page = $event" />
    </LoadState>
  </template>

  <template v-if="!formOnly && id">
    <button class="back-button" @click="emit('navigate', '/records')"><Icon name="chevron" :size="17" />生成记录</button>
    <LoadState :loading="loading" :error="error" @retry="revision++">
      <template v-if="detail">
        <header class="record-detail-header">
          <div class="record-detail-header-main"><h1>{{ detail.title }}</h1><div class="record-detail-meta"><button class="prompt-reference-badge" @click="emit('navigate', '/prompts/' + detail.prompt.id)"><Icon name="file" :size="15" />{{ detail.prompt.title }} · V{{ detail.version.version_no }}</button><span class="record-detail-meta-item">{{ detail.model.name }}</span><span class="record-detail-meta-item">{{ dateLabel(detail.generated_at, true) }}</span></div></div>
          <div class="detail-actions"><span class="rating-badge large" :class="{ unrated: detail.rating == null, zero: detail.rating === 0 }"><Icon name="star" :size="15" :filled="detail.rating > 0" />{{ ratingLabel(detail.rating) }}</span><button class="primary-button" @click="openForm(detail)">编辑记录</button></div>
        </header>
        <section class="record-detail-layout">
          <div class="record-detail-main">
            <article class="reading-card"><div class="reading-head"><div><span>实际输入</span><b>必填</b></div><button @click="copy(detail.input_text, '实际输入')"><Icon name="copy" :size="15" />复制</button></div><div class="reading-content pre-wrap">{{ detail.input_text }}</div></article>
            <article class="reading-card output-card"><div class="reading-head"><div><span>完整输出</span><b v-if="!detail.output_text" class="muted">未保存</b></div><button v-if="detail.output_text" @click="copy(detail.output_text, '完整输出')"><Icon name="copy" :size="15" />复制</button></div><OutputText v-if="detail.output_text" :text="detail.output_text" /><div v-else class="no-output">未保存完整输出</div></article>
          </div>
          <aside class="record-side-card">
            <h2>记录信息</h2><dl><div><dt>星级评分</dt><dd>{{ ratingLabel(detail.rating) }}</dd></div><div><dt>关联提示词</dt><dd>{{ detail.prompt.title }}</dd></div><div><dt>使用版本</dt><dd>V{{ detail.version.version_no }}</dd></div><div><dt>AI 模型</dt><dd>{{ detail.model.name }}</dd></div><div><dt>生成时间</dt><dd>{{ dateLabel(detail.generated_at, true) }}</dd></div></dl>
            <div class="record-note"><span>备注</span><p class="pre-wrap">{{ detail.remark || '暂无备注' }}</p></div>
            <div class="record-note"><span>建议</span><p class="pre-wrap">{{ detail.suggestion || '暂无建议' }}</p></div>
          </aside>
        </section>
      </template>
    </LoadState>
  </template>

  <Modal v-if="editor" :title="editing ? '编辑生成记录' : '登记生成结果'" :busy="saving" form @close="closeEditor">
    <form class="result-form" novalidate @submit.prevent="save">
      <div class="modal-form-scroll">
        <label>结果标题<input v-model="editor.title" maxlength="100" placeholder="未填写时将自动生成" /></label>
        <Dropdown v-model="editor.prompt_id" :options="[{ value: '', label: '请选择' }, ...promptChoices]" label="关联提示词" class="result-field-wide" field required :disabled="editing || Boolean(prompt) || choicesBusy" @update:model-value="choosePrompt" />
        <Dropdown v-model="editor.version_id" :options="versionChoices" label="实际使用版本" class="result-field-wide" field required :disabled="versionBusy" />
        <Dropdown v-model="editor.model_id" :options="enabledModels" label="AI 模型" field required :disabled="choicesBusy" />
        <button type="button" class="tool-button" @click="addingModel = { name: '', provider: '' }; formError = ''"><Icon name="plus" :size="16" />快捷新增模型</button>
        <div class="result-field-wide">
          <p :id="generationTimeLabel" class="generation-time-label">实际生成时间（北京时间）</p>
          <div class="generation-time-fields" role="group" :aria-labelledby="generationTimeLabel">
            <DatePicker :model-value="editor.generated_at.slice(0, 10)" label="实际生成日期" @update:model-value="chooseGenerationDate" />
            <input :value="editor.generated_at.slice(11)" :disabled="!editor.generated_at" aria-label="实际生成时刻" placeholder="HH:mm:ss" maxlength="8" :required="Boolean(editor.generated_at)" @input="changeGenerationTime" />
          </div>
        </div>
        <label class="result-field-wide">实际输入内容 <em>*</em><textarea v-model="editor.input_text" maxlength="50000" rows="4" required placeholder="粘贴本次发送给 AI 的完整内容" /></label>
        <label class="result-field-wide">完整输出（选填）<textarea v-model="editor.output_text" maxlength="100000" rows="5" placeholder="可粘贴 Markdown、代码或其他完整输出" /></label>
        <fieldset class="rating-field">
          <legend>星级评分（选填）</legend>
          <div class="rating-control"><span class="rating-current" :class="{ unrated: editor.rating == null, zero: editor.rating === 0 }">{{ ratingLabel(editor.rating) }}</span><div class="rating-stars">
            <div v-for="star in 5" :key="star" class="rating-star"><Icon name="star" :size="25" /><span class="rating-fill" :style="{ width: editor.rating >= star ? '100%' : editor.rating >= star - 0.5 ? '50%' : '0%' }"><Icon name="star" :size="25" filled /></span><button type="button" :aria-label="star - 0.5 + ' 星'" :aria-pressed="editor.rating === star - 0.5" @click="editor.rating = star - 0.5"></button><button type="button" :aria-label="star + ' 星'" :aria-pressed="editor.rating === star" @click="editor.rating = star"></button></div>
          </div><button type="button" class="rating-zero" :class="{ active: editor.rating === 0 }" @click="editor.rating = 0">0 星</button><button type="button" class="rating-clear" @click="editor.rating = null">清除评分</button></div>
        </fieldset>
        <label class="result-field-wide">备注（选填）<textarea v-model="editor.remark" maxlength="1000" rows="3" placeholder="记录主观感受或遇到的问题" /></label>
        <label class="result-field-wide">建议（选填）<textarea v-model="editor.suggestion" rows="3" placeholder="记录后续改进建议" /></label>
      </div>
      <p v-if="!addingModel && (formError || choicesError || versionError)" class="form-error result-save-error" role="alert">{{ formError || choicesError || versionError }}</p>
      <div class="modal-actions"><button type="button" :disabled="saving" @click="closeEditor">取消</button><button type="submit" :disabled="saving || choicesBusy || versionBusy">{{ saving ? '正在保存…' : choicesBusy || versionBusy ? '正在加载选项…' : editing ? '保存修改' : '保存记录' }}</button></div>
    </form>
  </Modal>
  <Modal v-if="addingModel" title="新增 AI 模型" :busy="saving" form @close="addingModel = null; formError = ''">
    <form @submit.prevent="addModel">
      <div class="modal-form-scroll"><label>完整模型名称<input v-model="addingModel.name" required maxlength="100" /></label><label>服务提供商<input v-model="addingModel.provider" required maxlength="100" /></label><p v-if="formError" class="form-error" role="alert">{{ formError }}</p></div>
      <div class="modal-actions"><button type="button" :disabled="saving" @click="addingModel = null; formError = ''">取消</button><button type="submit" :disabled="saving">添加模型</button></div>
    </form>
  </Modal>
  <Modal v-if="deleteTarget" title="删除生成记录" :busy="saving" @close="deleteTarget = null">
    <form @submit.prevent="remove"><div class="modal-form-scroll"><p>确认永久删除「{{ deleteTarget.title }}」？</p><p v-if="formError" class="form-error" role="alert">{{ formError }}</p></div><div class="modal-actions"><button type="button" :disabled="saving" @click="deleteTarget = null">取消</button><button type="submit" :disabled="saving">确认删除</button></div></form>
  </Modal>
</template>

<style scoped>
.generation-time-label { color: var(--text-secondary); font-size: var(--type-description-size); line-height: var(--type-description-line); margin-block-end: 7px; }
.generation-time-fields { display: grid; grid-template-columns: minmax(0, 1fr) minmax(6rem, max-content); gap: 8px; }
.generation-time-fields input { inline-size: 8rem; max-inline-size: 100%; }
.result-save-error { flex: 0 0 auto; margin: 8px 0 0; overflow-wrap: anywhere; }
</style>
