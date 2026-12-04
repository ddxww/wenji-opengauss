<script setup>
defineProps({ loading: Boolean, error: String, empty: String })
defineEmits(['retry'])
</script>

<template>
  <div v-if="loading" class="data-state" role="status">正在加载…</div>
  <div v-else-if="error" class="data-state" role="alert">
    <p>{{ error }}</p><button class="tool-button" @click="$emit('retry')">重试</button>
  </div>
  <div v-else-if="empty" class="data-state">{{ empty }}</div>
  <slot v-else />
</template>
