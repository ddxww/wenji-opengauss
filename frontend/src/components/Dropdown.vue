<script setup>
import { computed, ref, useId, watch } from 'vue'
import Icon from './Icon.vue'
import { useAnchoredPopover } from './useAnchoredPopover.js'

const props = defineProps({
  label: { type: String, required: true },
  options: { type: Array, required: true },
  icon: String,
  iconOnly: Boolean,
  placeholder: String,
  field: Boolean,
  required: Boolean,
  disabled: Boolean,
  heading: String,
  searchPlaceholder: String,
  remoteSearch: Boolean,
  emptyText: { type: String, default: '没有匹配的选项' },
  descriptionId: String,
  invalid: Boolean,
})
const model = defineModel()
const emit = defineEmits(['action', 'search'])
const id = useId()
const root = ref(null)
const trigger = ref(null)
const menu = ref(null)
const optionsList = ref(null)
const { open, show: showPanel, close, closeOutside, position, focusTrigger } = useAnchoredPopover(
  root, trigger, menu, () => props.remoteSearch ? optionsList.value : null,
)
const searchInput = ref(null)
const query = ref('')
const visibleOptions = computed(() => {
  if (props.remoteSearch) return props.options
  const term = query.value.trim().toLowerCase()
  return term ? props.options.filter(option => option.label.toLowerCase().includes(term)) : props.options
})
const firstEnabledOption = computed(() => visibleOptions.value.find(option => !option.disabled))

defineExpose({ focusTrigger })

function selected(option) {
  return Array.isArray(model.value) ? model.value.includes(option.value) : model.value === option.value
}

function menuItems() {
  return Array.from(menu.value.querySelectorAll('button:not(:disabled)'))
}

function focusItem(items, index) {
  items[(index + items.length) % items.length]?.focus()
}

function show(edge) {
  if (props.disabled) return
  query.value = ''
  showPanel()

  if (searchInput.value) {
    searchInput.value.focus({ preventScroll: true })
    return
  }

  const items = menuItems()
  const current = items.findIndex(item => item.getAttribute('aria-checked') === 'true')
  focusItem(items, edge === 'last' ? items.length - 1 : edge === 'first' ? 0 : Math.max(0, current))
}

function choose(option) {
  if (option.action) {
    close(true)
    emit('action', option.action)
  } else if (Array.isArray(model.value)) {
    model.value = selected(option)
      ? model.value.filter(value => value !== option.value)
      : [...model.value, option.value]
  } else {
    model.value = option.value
    close(true)
  }
}

function onKeydown(event) {
  if (event.isComposing) return
  if (event.key === 'Escape' && open.value) {
    event.preventDefault()
    event.stopPropagation()
    close(true)
    return
  }

  if (event.target === searchInput.value) {
    if (event.key === 'Enter') event.preventDefault()
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const items = menuItems()
      focusItem(items, event.key === 'ArrowDown' ? 0 : items.length - 1)
    }
    return
  }

  const items = menuItems()
  const index = items.indexOf(event.target)
  if (searchInput.value && open.value && (
    (event.key === 'ArrowUp' && index === 0) || (event.key === 'ArrowDown' && index === items.length - 1)
  )) {
    event.preventDefault()
    searchInput.value.focus({ preventScroll: true })
    return
  }
  const destinations = { ArrowDown: index + 1, ArrowUp: index < 0 ? -1 : index - 1, Home: 0, End: items.length - 1 }
  if (!Object.hasOwn(destinations, event.key)) return
  event.preventDefault()
  if (open.value) focusItem(items, destinations[event.key])
  else show(event.key === 'ArrowUp' || event.key === 'End' ? 'last' : 'first')
}

watch(() => props.disabled, disabled => { if (disabled) close() })
watch([visibleOptions, model], position, { flush: 'post' })
watch([open, query], ([isOpen, term]) => {
  if (!props.remoteSearch) return
  if (isOpen) optionsList.value.scrollTop = 0
  emit('search', isOpen ? term.trim() : null)
})
</script>

<template>
  <div ref="root" class="dropdown-select" :class="{ 'dropdown-field': field }" @focusout="closeOutside" @keydown="onKeydown">
    <label v-if="field" :for="id + '-trigger'">{{ label }} <em v-if="required">*</em></label>
    <button
      :id="id + '-trigger'"
      ref="trigger"
      type="button"
      :class="field ? 'field-trigger' : iconOnly ? 'icon-trigger' : 'tool-button'"
      :disabled="disabled"
      :aria-haspopup="searchPlaceholder ? 'dialog' : 'menu'"
      :aria-expanded="open"
      :aria-controls="id + '-menu'"
      :aria-describedby="descriptionId"
      :aria-invalid="invalid || undefined"
      :aria-label="iconOnly ? label : label + '：' + (placeholder || options.find(selected)?.label || '请选择')"
      @click="open ? close(true) : show()"
    >
      <Icon v-if="icon" :name="icon" :size="iconOnly ? 19 : 17" />
      <span v-if="!iconOnly" class="dropdown-value" :title="remoteSearch ? placeholder : undefined">{{ placeholder || options.find(selected)?.label || '请选择' }}</span>
      <Icon v-if="!iconOnly" name="chevron" :size="14" />
    </button>
    <div :id="id + '-menu'" ref="menu" class="anchored-popover select-menu" :class="{ 'remote-select-menu': remoteSearch }" popover="manual" :role="searchPlaceholder ? 'dialog' : 'menu'" :aria-label="label">
      <p v-if="heading" class="menu-heading">{{ heading }}</p>
      <div v-if="searchPlaceholder" class="select-search">
        <Icon name="search" :size="16" />
        <input ref="searchInput" v-model="query" type="search" :maxlength="remoteSearch ? 100 : undefined" :placeholder="searchPlaceholder" :aria-label="searchPlaceholder" autocomplete="off" />
      </div>
      <p v-if="searchPlaceholder && !visibleOptions.length" class="menu-empty" role="status">{{ emptyText }}</p>
      <div ref="optionsList" class="select-options" :role="searchPlaceholder ? 'group' : 'presentation'" :aria-label="searchPlaceholder ? '选项' : undefined">
        <button
          v-for="option in visibleOptions"
          :key="option.action ?? option.value"
          type="button"
          :role="searchPlaceholder ? undefined : option.action ? 'menuitem' : Array.isArray(model) ? 'menuitemcheckbox' : 'menuitemradio'"
          :aria-checked="searchPlaceholder || option.action ? undefined : selected(option)"
          :aria-pressed="searchPlaceholder && !option.action ? selected(option) : undefined"
          :class="{ 'menu-action': option.action }"
          :tabindex="searchPlaceholder && option === firstEnabledOption ? 0 : -1"
          :disabled="option.disabled"
          :title="option.label"
          @click="choose(option)"
        >
          <span v-if="option.tag" class="tag-dot" aria-hidden="true"></span>
          <span class="dropdown-value">{{ option.label }}</span>
          <Icon v-if="!option.action && selected(option)" name="check" :size="14" />
        </button>
      </div>
      <slot name="footer" />
    </div>
  </div>
</template>

<style scoped>
.dropdown-select {
  min-inline-size: 0;
  max-inline-size: 100%;
}

.dropdown-select > button:not(.icon-trigger) {
  inline-size: 100%;
  max-inline-size: min(100%, 12rem);
}

.dropdown-select > button > svg, .select-menu button > svg, .tag-dot {
  flex: none;
}

.dropdown-value {
  flex: 1;
  min-inline-size: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  text-align: start;
}

.dropdown-field > .field-trigger {
  display: flex;
  align-items: center;
  gap: 7px;
  max-inline-size: none;
  min-block-size: 42px;
  margin-block-start: 7px;
  padding: 10px 11px;
  color: var(--text-body);
  background: #f6f7f8;
  border: 1px solid transparent;
  border-radius: 11px;
  font-size: var(--type-control-size);
  font-weight: 400;
  line-height: var(--type-description-line);
}

.select-menu {
  inline-size: max-content;
  min-inline-size: min(max(144px, var(--trigger-width, 0px)), calc(100vw - 2 * var(--dropdown-gutter)));
  max-inline-size: min(max(20rem, var(--trigger-width, 0px)), calc(100vw - 2 * var(--dropdown-gutter)));
  padding: 7.5px 0;
  border-radius: 15px;
}

.remote-select-menu {
  min-inline-size: min(max(15rem, var(--trigger-width, 0px)), calc(100vw - 2 * var(--dropdown-gutter)));
  --popover-max-height: 320px;
  max-block-size: min(var(--popover-max-height), var(--available-height, var(--popover-max-height)));
  overflow: hidden;
}

.remote-select-menu:popover-open {
  display: flex;
  flex-direction: column;
}

.remote-select-menu > :not(.select-options) { flex: none; }
.remote-select-menu .select-search { position: static; }

.remote-select-menu .select-options {
  min-height: 0;
  min-width: 0;
  margin-inline: 8px;
  padding-block-end: 6px;
  padding-inline-end: 4px;
  overflow-x: hidden;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.remote-select-menu .select-options button {
  padding-inline: 8px;
  border-radius: 8px;
}

.select-menu button {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  min-height: 34px;
  padding: 0 16px;
  color: #50524e;
  font-family: var(--font-sans);
  font-size: var(--type-menu-size);
  font-weight: 500;
  line-height: var(--type-control-line);
}

.select-menu button:is([aria-checked="false"], [aria-pressed="false"])::after { content: ''; flex: 0 0 14px; }
.select-menu button:hover:not(:disabled), .select-menu button:focus-visible { background: #f3f5f6; }
.select-menu button:focus-visible { outline-offset: -3px; border-radius: 8px; }
.select-menu svg { color: var(--text-heading); }
.menu-heading { padding: 3px 16px; color: var(--text-supporting); font-size: var(--type-meta-size); line-height: var(--type-meta-line); }
.select-menu button[aria-checked] + .menu-action { border-block-start: 1px solid #e9edf0; }

.select-search {
  position: sticky;
  inset-block-start: 0;
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 0 8px 5px;
  padding-inline: 9px;
  background: #f6f7f8;
  border: 1px solid #e9edf0;
  border-radius: 9px;
}

.select-search:focus-within { border-color: #9fb3d1; }
.select-search > svg { flex: none; color: var(--text-secondary); }
.select-search input,
.select-search input:focus {
  min-inline-size: 0;
  inline-size: 100%;
  min-block-size: 33px;
  padding: 4px 0;
  border: 0;
  outline: 0;
  background: transparent;
  box-shadow: none;
  color: var(--text-body);
  font-size: var(--type-control-size);
  line-height: var(--type-control-line);
}

.menu-empty {
  margin: 0;
  padding: 8px 16px;
  color: var(--text-secondary);
  font-size: var(--type-meta-size);
  line-height: var(--type-meta-line);
}

</style>
