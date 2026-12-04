<script setup>
import { onMounted, ref, useId } from 'vue'
import Icon from './Icon.vue'

defineProps({ title: String, label: String, busy: Boolean, form: Boolean })
const emit = defineEmits(['close'])
const dialog = ref(null)
const titleId = useId()
onMounted(() => dialog.value.showModal())
</script>

<template>
  <dialog ref="dialog" class="app-dialog" :aria-labelledby="titleId" @cancel.prevent="!busy && emit('close')" @click.self="!busy && emit('close')">
    <div class="modal" :class="{ 'form-modal': form }">
      <div class="modal-header">
        <div><p v-if="label">{{ label }}</p><h2 :id="titleId">{{ title }}</h2></div>
        <button type="button" :disabled="busy" aria-label="关闭" @click="emit('close')"><Icon name="close" /></button>
      </div>
      <slot />
    </div>
  </dialog>
</template>
