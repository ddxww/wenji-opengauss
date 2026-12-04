<script setup>
import { computed, nextTick, ref, useId } from 'vue'
import Icon from './Icon.vue'
import { useAnchoredPopover } from './useAnchoredPopover.js'

const props = defineProps({ label: String, range: Boolean })
const value = defineModel({ required: true })
const id = useId()
const root = ref(null)
const trigger = ref(null)
const panel = ref(null)
const { open, show, close, closeOutside, position } = useAnchoredPopover(root, trigger, panel)

const weekdays = ['一', '二', '三', '四', '五', '六', '日']
const presets = [['今天', 1], ['最近 7 天', 7], ['最近 30 天', 30]]
const chinaDate = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' })
const dayLabel = new Intl.DateTimeFormat('zh-CN', { timeZone: 'UTC', dateStyle: 'full' })
const today = ref(chinaDate.format())
const month = ref(today.value.slice(0, 7))
const focused = ref(today.value)
const activeEnd = ref('start')
const draft = ref({ start: '', end: '' })

const dateObject = day => new Date(day + 'T00:00:00Z')
const dateKey = date => date.toISOString().slice(0, 10)
const addDays = (day, offset) => dateKey(new Date(dateObject(day).getTime() + offset * 86400000))
const mondayOffset = day => (dateObject(day).getUTCDay() + 6) % 7

const monthTitle = computed(() => `${month.value.slice(0, 4)}年${Number(month.value.slice(5))}月`)
const weeks = computed(() => {
  const first = `${month.value}-01`
  const monday = addDays(first, -mondayOffset(first))
  return Array.from({ length: 6 }, (_, row) => Array.from({ length: 7 }, (_, column) => addDays(monday, row * 7 + column)))
})
const selected = computed(() => props.range ? draft.value : { start: value.value, end: '' })
const display = computed(() => {
  if (!props.range) return value.value || '选择日期'
  const { start, end } = value.value
  if (start && end) return start === end ? start : `${start} 至 ${end}`
  if (start) return `${start} 起`
  if (end) return `截至 ${end}`
  return props.label
})

function setFocus(day, restore = false) {
  focused.value = day
  month.value = day.slice(0, 7)
  if (restore) nextTick(() => panel.value?.querySelector(`[data-day="${day}"]`)?.focus({ preventScroll: true }))
}

function toggle() {
  if (open.value) { close(true); return }
  today.value = chinaDate.format()
  if (props.range) draft.value = { ...value.value }
  activeEnd.value = 'start'
  setFocus(selected.value.start || selected.value.end || today.value)
  nextTick(() => {
    show()
    setFocus(focused.value, true)
  })
}

function shiftMonth(day, offset) {
  const date = dateObject(day)
  const originalDay = date.getUTCDate()
  date.setUTCDate(1)
  date.setUTCMonth(date.getUTCMonth() + offset + 1, 0)
  date.setUTCDate(Math.min(originalDay, date.getUTCDate()))
  return dateKey(date)
}

function focusBoundary(boundary) {
  activeEnd.value = boundary
  setFocus(draft.value[boundary] || focused.value)
}

function apply(range) {
  value.value = range
  close(true)
}

function clearDates() {
  if (!props.range) { apply(''); return }
  draft.value = { start: '', end: '' }
  activeEnd.value = 'start'
}

function choose(day) {
  if (!props.range) { apply(day); return }
  setFocus(day, true)
  if (activeEnd.value === 'start') {
    const end = draft.value.end
    draft.value = { start: day, end: end && end >= day ? end : '' }
    activeEnd.value = 'end'
  } else {
    const start = draft.value.start
    draft.value = start && day < start ? { start: day, end: start } : { start, end: day }
  }
}

function isEndpoint(day) {
  return day === selected.value.start || day === selected.value.end
}

function dayClass(day) {
  const { start, end } = selected.value
  return {
    'other-month': !day.startsWith(month.value),
    'in-range': start && end && day >= start && day <= end,
    'range-start': day === start,
    'range-end': day === end,
  }
}

function onCalendarKey(event, day) {
  const offsets = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7, Home: -mondayOffset(day), End: 6 - mondayOffset(day) }
  if (Object.hasOwn(offsets, event.key)) {
    event.preventDefault()
    setFocus(addDays(day, offsets[event.key]), true)
  } else if (event.key === 'PageUp' || event.key === 'PageDown') {
    event.preventDefault()
    setFocus(shiftMonth(day, (event.key === 'PageUp' ? -1 : 1) * (event.shiftKey ? 12 : 1)), true)
  }
}

function onEscape(event) {
  if (!open.value) return
  event.preventDefault()
  event.stopPropagation()
  close(true)
}
</script>

<template>
  <div ref="root" class="date-picker" @focusout="closeOutside" @keydown.esc="onEscape">
    <button
      :id="id + '-trigger'" ref="trigger" type="button" :class="range ? 'tool-button date-trigger' : 'date-trigger date-field-trigger'"
      aria-haspopup="dialog" :aria-expanded="open" :aria-controls="id + '-panel'"
      :aria-label="display === label ? label : `${label}：${display}`" @click="toggle"
    >
      <Icon :name="range ? 'clock' : 'calendar'" :size="16" />
      <span>{{ display }}</span>
      <Icon name="chevron" :size="14" />
    </button>
    <div :id="id + '-panel'" ref="panel" class="anchored-popover date-panel" role="dialog" :aria-label="`${label}选择器`" popover="manual" @vue:updated="position">
      <div v-if="range" class="date-range-fields" role="group" aria-label="日期范围">
        <button type="button" :aria-pressed="activeEnd === 'start'" @click="focusBoundary('start')"><span>起始日期</span><strong>{{ draft.start || '选择日期' }}</strong></button>
        <button type="button" :aria-pressed="activeEnd === 'end'" @click="focusBoundary('end')"><span>结束日期</span><strong>{{ draft.end || '选择日期' }}</strong></button>
      </div>
      <div class="calendar-heading">
        <strong :id="id + '-month'" aria-live="polite">{{ monthTitle }}</strong>
        <div class="calendar-navigation">
          <button type="button" class="previous-month" aria-label="上个月" @click="setFocus(shiftMonth(focused, -1))"><Icon name="chevron" :size="18" /></button>
          <button type="button" class="next-month" aria-label="下个月" @click="setFocus(shiftMonth(focused, 1))"><Icon name="chevron" :size="18" /></button>
        </div>
      </div>
      <table class="calendar-grid" :aria-labelledby="id + '-month'">
        <thead><tr><th v-for="day in weekdays" :key="day" scope="col">{{ day }}</th></tr></thead>
        <tbody>
          <tr v-for="week in weeks" :key="week[0]">
            <td v-for="day in week" :key="day" :class="dayClass(day)">
              <button type="button" :data-day="day" :tabindex="day === focused ? 0 : -1" :aria-label="dayLabel.format(dateObject(day))" :aria-pressed="isEndpoint(day)" :aria-current="day === today ? 'date' : undefined" @click="choose(day)" @keydown="onCalendarKey($event, day)">{{ Number(day.slice(8)) }}</button>
            </td>
          </tr>
        </tbody>
      </table>
      <div v-if="range" class="date-presets" aria-label="快捷时间" role="group">
        <button v-for="[name, days] in presets" :key="days" type="button" @click="apply({ start: addDays(today, 1 - days), end: today })">{{ name }}</button>
      </div>
      <div class="date-footer">
        <button type="button" @click="clearDates">{{ range ? '清空日期' : '清空' }}</button>
        <button type="button" class="date-apply" @click="apply(range ? draft : today)">{{ range ? '应用筛选' : '今天' }}</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.date-picker { min-inline-size: 0; }
.date-trigger { display: flex; align-items: center; gap: 7px; max-inline-size: 100%; }
.date-trigger > svg { flex: none; }
.date-trigger > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.date-trigger[aria-expanded='true'] { background: #f3f5f7; }
.date-picker > .date-field-trigger {
  inline-size: 100%; min-block-size: 42px; justify-content: flex-start; padding: 8px 11px;
  color: var(--text-body); background: #f6f7f8; border-radius: 11px; font-weight: 400;
}
.date-field-trigger > span { flex: 1; text-align: start; }
.date-panel { inline-size: min(21rem, calc(100vw - 2 * var(--dropdown-gutter))); padding: 14px; border-radius: 20px; background: #fff; color: var(--text-body); }
.date-range-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-block-end: 12px; }
.date-range-fields > button { display: grid; gap: 2px; padding: 6px 9px; text-align: start; border: 1px solid #e9edf0; border-radius: 10px; }
.date-range-fields > button[aria-pressed='true'] { background: #f3f5f7; border-color: #dbe1e7; }
.date-range-fields span { color: var(--text-secondary); font-size: var(--type-meta-size); line-height: var(--type-meta-line); }
.date-range-fields strong { color: var(--text-heading); font-size: var(--type-menu-size); font-weight: 500; }
.calendar-heading, .calendar-navigation, .date-presets, .date-footer { display: flex; align-items: center; gap: 6px; }
.calendar-heading, .date-footer { justify-content: space-between; }
.calendar-heading { margin-block-end: 4px; color: var(--text-heading); font-size: var(--type-control-size); }
.calendar-navigation button { display: grid; place-items: center; inline-size: 30px; block-size: 30px; border-radius: 8px; }
.previous-month svg { transform: rotate(90deg); }
.next-month svg { transform: rotate(-90deg); }
.calendar-grid { inline-size: 100%; border-spacing: 0 2px; table-layout: fixed; text-align: center; }
.calendar-grid th { padding-block: 4px; color: var(--text-supporting); font-size: var(--type-meta-size); line-height: var(--type-meta-line); font-weight: 500; }
.calendar-grid td { padding: 0; }
.calendar-grid button { inline-size: 100%; block-size: 33px; border-radius: 9px; color: var(--text-body); font-size: var(--type-menu-size); }
.calendar-grid .other-month button { color: var(--text-supporting); }
.calendar-grid button[aria-current='date'] { box-shadow: inset 0 0 0 1px #d4dde8; }
.calendar-grid .in-range { background: #e8f1fc; }
.calendar-grid .range-start { border-start-start-radius: 9px; border-end-start-radius: 9px; }
.calendar-grid .range-end { border-start-end-radius: 9px; border-end-end-radius: 9px; }
.calendar-grid button[aria-pressed='true'], .date-footer .date-apply { color: #fff; background: #17191c; }
.calendar-grid button:focus-visible { outline-offset: -2px; }
.calendar-navigation button:hover, .calendar-grid button[aria-pressed='false']:hover, .date-footer > button:first-child:hover { background: #f0f2f5; }
.calendar-grid .in-range button[aria-pressed='false']:hover { background: #dce9f8; }
.date-presets { flex-wrap: wrap; margin-block-start: 8px; }
.date-presets button, .date-footer button { padding: 6px 10px; border-radius: 9px; font-size: var(--type-meta-size); line-height: var(--type-meta-line); }
.date-presets button { color: var(--text-secondary); background: #f4f6f8; }
.date-presets button:hover { background: #e8eef5; }
.date-footer { margin-block-start: 11px; padding-block-start: 10px; border-block-start: 1px solid #edf0f3; }
.date-footer .date-apply:hover { background: #303740; }
</style>
