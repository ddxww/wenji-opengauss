<script setup>
import { computed, onMounted, ref } from 'vue'
import { wenjiApi } from '../api/api.js'
import Icon from '../components/Icon.vue'
import Dropdown from '../components/Dropdown.vue'
import LoadState from '../components/LoadState.vue'
import Modal from '../components/Modal.vue'
import { allPages, colors, message } from './data.js'

const props = defineProps({ kind: { type: String, required: true }, compact: Boolean })
const emit = defineEmits(['notify', 'changed'])
const api = wenjiApi[props.kind]
const models = props.kind === 'models'
const tags = props.kind === 'tags'
const label = models ? 'AI 模型' : tags ? '标签' : '分类'
const items = ref([])
const query = ref('')
const active = ref('')
const statusOptions = [
  { value: '', label: '全部状态' },
  { value: 'on', label: '已启用' },
  { value: 'off', label: '已停用' },
]
const colorOptions = colors.map(color => ({ value: color, label: color, color }))
const loading = ref(true)
const error = ref('')
const saving = ref(false)
const formError = ref('')
const editor = ref(null)
const removing = ref(null)
const visible = computed(() => items.value.filter(item => {
  const matches = (item.name + ' ' + (item.provider ?? '')).toLowerCase().includes(query.value.trim().toLowerCase())
  return matches && (active.value === '' || item.is_active === (active.value === 'on'))
}))

async function load() {
  loading.value = true
  error.value = ''
  try {
    items.value = await allPages(api.list)
  } catch (failure) {
    error.value = message(failure)
  } finally {
    loading.value = false
  }
}

function edit(item) {
  editor.value = { id: item?.id, name: item?.name ?? '', provider: item?.provider ?? '', remark: item?.remark ?? '', is_active: item?.is_active ?? true, color: item?.color ?? colors[0], referenced: Boolean(item?.referenced_result_count) }
  formError.value = ''
}

async function perform(action, notice, { revealTag = false } = {}) {
  if (saving.value) return
  saving.value = true
  formError.value = ''
  try {
    await action()
    if (revealTag) query.value = ''
    editor.value = null
    removing.value = null
    emit('notify', notice)
    emit('changed')
    await load()
  } catch (failure) {
    formError.value = message(failure)
  } finally {
    saving.value = false
  }
}

function save() {
  const item = editor.value
  if (!item.name.trim() || (models && !item.provider.trim())) { formError.value = '请填写必填项。'; return }
  const payload = { name: item.name.trim() }
  if (models) {
    if (item.referenced) delete payload.name
    else payload.provider = item.provider.trim()
    payload.remark = item.remark
    payload.is_active = item.is_active
  }
  if (tags) payload.color = item.color
  const action = item.id ? () => api.update(item.id, payload) : () => api.create(payload)
  perform(action, label + (item.id ? '已保存' : '已添加'), { revealTag: tags && !item.id })
}

onMounted(load)
</script>

<template>
  <header v-if="!compact" class="page-header">
    <div><h1>系统设置</h1><p class="subtitle">维护登记生成结果时使用的 AI 模型信息。</p></div>
    <button class="primary-button" aria-label="新增模型" @click="edit()"><Icon name="plus" /><span class="compact-action">新增模型</span></button>
  </header>
  <section v-if="!compact" class="settings-card">
    <div class="settings-heading">
      <div><h2>AI 模型管理</h2><p>已启用的模型可用于登记新的生成结果。</p></div>
      <div class="tools">
        <label class="search-box compact"><Icon name="search" :size="17" /><input v-model="query" placeholder="搜索模型或服务商" /></label>
        <Dropdown v-if="models" v-model="active" :options="statusOptions" label="状态" />
      </div>
    </div>
    <LoadState :loading="loading" :error="error" :empty="!visible.length ? '暂无匹配的' + label + '。' : ''" @retry="load">
      <div class="model-table">
        <div class="model-table-head"><span>模型</span><span>服务提供商</span><span>关联记录</span><span>状态</span><span></span></div>
        <div v-for="item in visible" :key="item.id" class="model-row">
          <div class="model-name"><div><Icon name="spark" :size="17" /></div><span><strong>{{ item.name }}</strong><small>{{ item.remark }}</small></span></div>
          <span>{{ item.provider }}</span><span>{{ item.result_count }} 条</span><span class="status" :class="{ enabled: item.is_active }"><i></i>{{ item.is_active ? '已启用' : '已停用' }}</span>
          <details class="dropdown-wrap ui-menu text-end"><summary :aria-label="item.name + '的更多操作'"><Icon name="more" /></summary>
            <div class="dropdown"><button @click="edit(item)">编辑模型</button><button :disabled="saving" @click="perform(() => api.update(item.id, { is_active: !item.is_active }), item.is_active ? '模型已停用' : '模型已启用')">{{ item.is_active ? '停用' : '启用' }}</button><button :disabled="!!item.referenced_result_count" @click="removing = item">删除模型</button></div>
          </details>
        </div>
      </div>
    </LoadState>
    <p v-if="formError && !editor && !removing" class="form-error" role="alert">{{ formError }}</p>
  </section>

  <section v-else class="directory-compact">
    <div class="directory-toolbar">
      <label class="directory-search">
        <Icon name="search" :size="17" />
        <input v-model="query" type="search" :aria-label="'搜索' + label" :placeholder="'搜索' + label" />
      </label>
      <button type="button" class="tool-button" @click="edit()"><Icon name="plus" :size="16" />新增{{ label }}</button>
    </div>
    <div class="directory-results">
      <LoadState :loading="loading" :error="error" :empty="!visible.length ? '暂无匹配的' + label + '。' : ''" @retry="load">
        <ul class="directory-list">
          <li v-for="item in visible" :key="item.id" class="directory-row">
            <div class="directory-item">
              <span v-if="tags" class="tag-dot" :style="{ background: item.color }" aria-hidden="true"></span>
              <span class="directory-name">{{ item.name }}</span>
              <small>{{ item.prompt_count }} 条</small>
            </div>
            <div class="directory-actions">
              <button type="button" class="tool-button" @click="edit(item)">编辑</button>
              <button type="button" class="tool-button" @click="removing = item">删除</button>
            </div>
          </li>
        </ul>
      </LoadState>
    </div>
  </section>

  <Modal v-if="editor" :title="(editor.id ? '编辑' : '新增') + (models ? ' ' : '') + label" :label="models ? '模型信息' : ''" :busy="saving" form @close="editor = null">
    <form @submit.prevent="save">
      <div class="modal-form-scroll">
        <label>{{ models ? '完整模型名称' : label + '名称' }} <em>*</em><input v-model="editor.name" required :maxlength="models ? 100 : tags ? 30 : 40" :disabled="editor.referenced" autofocus :placeholder="models ? '例如：Claude 3.7 Sonnet' : ''" /></label>
        <template v-if="models">
          <label>服务提供商 <em>*</em><input v-model="editor.provider" required maxlength="100" :disabled="editor.referenced" placeholder="例如：Anthropic" /></label>
          <label>备注<textarea v-model="editor.remark" maxlength="1000" rows="3" placeholder="适用任务或其他说明" /></label>
          <label class="checkbox-label"><input v-model="editor.is_active" type="checkbox" />{{ editor.id ? '启用模型' : '创建后立即启用' }}</label>
        </template>
        <Dropdown v-if="tags" v-model="editor.color" :options="colorOptions" label="颜色" field />
        <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>
      </div>
      <div class="modal-actions"><button type="button" :disabled="saving" @click="editor = null">取消</button><button type="submit" :disabled="saving">{{ saving ? '正在保存…' : editor.id ? '保存修改' : models ? '添加模型' : '添加' + label }}</button></div>
    </form>
  </Modal>
  <Modal v-if="removing" :title="'删除' + label" :busy="saving" @close="removing = null">
    <form @submit.prevent="perform(() => api.remove(removing.id), label + '已删除')">
      <div class="modal-form-scroll"><p>确认删除「{{ removing.name }}」？</p><p v-if="!models">{{ tags ? '会解除与提示词的标签关联。' : '该分类中的提示词会移至未分类。' }}</p><p v-if="formError" class="form-error" role="alert">{{ formError }}</p></div>
      <div class="modal-actions"><button type="button" :disabled="saving" @click="removing = null">取消</button><button type="submit" :disabled="saving">确认删除</button></div>
    </form>
  </Modal>
</template>

<style scoped>
.directory-compact {
  display: flex;
  flex-direction: column;
  min-block-size: 0;
}

.directory-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding-block-end: 12px;
  border-block-end: 1px solid #edf0f2;
}

.directory-search {
  display: flex;
  flex: 1 1 10rem;
  align-items: center;
  gap: 9px;
  min-inline-size: 0;
  padding: 9px 12px;
  border: 1px solid #e5e8ec;
  border-radius: 20px;
  color: var(--text-supporting);
  background: #fff;
}

.directory-search:focus-within {
  border-color: #8fa5c3;
  box-shadow: 0 0 0 3px rgb(82 111 168 / 9%);
}

.directory-search svg, .directory-toolbar > button, .directory-item .tag-dot {
  flex: none;
}

.directory-search input {
  flex: 1;
  min-inline-size: 0;
  padding: 0;
  border: 0;
  outline: none;
  color: var(--text-body);
  background: transparent;
  font-size: var(--type-control-size);
  line-height: var(--type-control-line);
}

.directory-results {
  min-block-size: 0;
  overflow: auto;
  overscroll-behavior: contain;
}

.directory-list {
  padding: 0;
  list-style: none;
}

.directory-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px;
  padding-block: 8px;
  border-block-end: 1px solid #edf0f2;
}

.directory-item, .directory-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.directory-name {
  min-inline-size: 0;
  overflow-wrap: anywhere;
}

.directory-item small {
  flex: none;
  white-space: nowrap;
  color: var(--text-supporting);
}
</style>
