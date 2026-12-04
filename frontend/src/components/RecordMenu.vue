<script setup>
import { ref, useId } from 'vue'
import Icon from './Icon.vue'
import { useAnchoredPopover } from './useAnchoredPopover.js'

const emit = defineEmits(['edit', 'remove'])
const id = useId()
const root = ref(null)
const trigger = ref(null)
const panel = ref(null)
const { open, show, close, closeOutside } = useAnchoredPopover(root, trigger, panel)

function toggle() {
  if (open.value) close(true)
  else show()
}

function dismiss(event) {
  if (!open.value) return
  event.stopPropagation()
  event.preventDefault()
  close(true)
}
</script>

<template>
  <div ref="root" @click.stop @focusout="closeOutside" @keydown.esc="dismiss">
    <button ref="trigger" type="button" class="row-more" aria-label="记录更多操作" :aria-expanded="open" :aria-controls="id" @click="toggle">
      <Icon name="more" />
    </button>
    <div :id="id" ref="panel" class="dropdown record-menu-panel" popover="manual">
      <button type="button" @click="close(true); emit('edit')">编辑记录</button>
      <button type="button" @click="close(true); emit('remove')">删除记录</button>
    </div>
  </div>
</template>

<style scoped>
.record-menu-panel {
  --dropdown-gap: 7px;
  --dropdown-gutter: 12px;
  position: fixed;
  inset: auto;
  margin: 0;
  min-width: 124px;
  max-height: min(16rem, var(--available-height, 16rem));
  overflow: auto;
}
</style>
