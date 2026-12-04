<script setup>
import { computed, ref, useId } from 'vue'
import Dropdown from './Dropdown.vue'
import Icon from './Icon.vue'

const props = defineProps({
  tags: { type: Array, required: true },
  initialTags: { type: Array, default: () => [] },
  disabled: Boolean,
  error: String,
})
const model = defineModel({ type: Array, required: true })
const dropdown = ref(null)
const messageId = useId()
const limit = 20
const atLimit = computed(() => model.value.length >= limit)
const tagsById = computed(() => new Map([...props.initialTags, ...props.tags].map(tag => [tag.id, tag])))
const picked = computed(() => model.value.map(id => tagsById.value.get(id) ?? { id, name: `标签 #${id}` }))
const options = computed(() => Array.from(tagsById.value.values(), tag => ({
  value: tag.id,
  label: tag.name,
  color: tag.color,
  disabled: atLimit.value && !model.value.includes(tag.id),
})))

function remove(id) {
  model.value = model.value.filter(tagId => tagId !== id)
  dropdown.value.focusTrigger()
}
</script>

<template>
  <div class="tag-picker">
    <Dropdown
      ref="dropdown"
      v-model="model"
      :options="options"
      label="关联标签"
      placeholder="选择标签"
      search-placeholder="搜索标签"
      :empty-text="options.length ? '没有匹配的标签' : '暂无标签可选'"
      :disabled="disabled"
      :invalid="Boolean(error)"
      :description-id="error || atLimit ? messageId : undefined"
      icon="tag"
      field
    />
    <ul v-if="picked.length" class="picked-tags" aria-label="已选标签">
      <li v-for="tag in picked" :key="tag.id" class="picked-tag">
        <span v-if="tag.color" class="tag-dot" :style="{ background: tag.color }"></span>
        <span class="picked-name">{{ tag.name }}</span>
        <button type="button" :aria-label="'移除标签 ' + tag.name" :disabled="disabled" @click="remove(tag.id)">
          <Icon name="close" :size="14" />
        </button>
      </li>
    </ul>
    <p v-if="error" :id="messageId" class="inline-form-error" role="alert">{{ error }}</p>
    <p v-else-if="atLimit" :id="messageId" class="tag-limit" role="status">最多关联 {{ limit }} 个标签</p>
  </div>
</template>

<style scoped>
.tag-picker { min-inline-size: 0; }

.picked-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
}

.picked-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-inline-size: 0;
  max-inline-size: 100%;
  padding: 2px 3px 2px 9px;
  border-radius: 999px;
  background: #f0f2f4;
  color: var(--text-body);
  font-size: var(--type-meta-size);
  line-height: var(--type-meta-line);
}

.picked-name { overflow-wrap: anywhere; }
.picked-tag .tag-dot { flex: none; }

.picked-tag button {
  display: grid;
  place-items: center;
  flex: none;
  inline-size: 24px;
  block-size: 24px;
  border-radius: 50%;
  color: var(--text-secondary);
}

.picked-tag button:hover:not(:disabled) { background: #e3e7eb; color: var(--text-heading); }

.tag-picker p {
  margin: 6px 0 0;
  font-size: var(--type-meta-size);
  line-height: var(--type-meta-line);
}

.tag-limit { color: var(--text-secondary); }
</style>
