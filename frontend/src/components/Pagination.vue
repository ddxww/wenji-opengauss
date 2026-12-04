<script setup>
import { computed } from 'vue'
const props = defineProps({ page: Number, size: Number, total: Number })
const emit = defineEmits(['change'])
const last = computed(() => Math.max(1, Math.ceil(props.total / props.size)))
const pages = computed(() => {
  if (last.value <= 7) return Array.from({ length: last.value }, (_, index) => index + 1)
  const shown = [...new Set([1, props.page - 1, props.page, props.page + 1, last.value])]
    .filter(page => page > 0 && page <= last.value).sort((a, b) => a - b)
  return shown.flatMap((page, index) => index && page > shown[index - 1] + 1 ? ['…' + index, page] : [page])
})
</script>

<template>
  <nav v-if="last > 1" class="pagination" aria-label="分页">
    <button class="pagination-direction" :disabled="page <= 1" @click="emit('change', page - 1)">上一页</button>
    <div class="pagination-pages">
      <template v-for="number in pages" :key="number">
        <button v-if="typeof number === 'number'" :class="{ active: page === number }" :aria-current="page === number ? 'page' : undefined" @click="emit('change', number)">{{ number }}</button>
        <span v-else class="pagination-ellipsis">…</span>
      </template>
    </div>
    <button class="pagination-direction" :disabled="page >= last" @click="emit('change', page + 1)">下一页</button>
  </nav>
</template>
