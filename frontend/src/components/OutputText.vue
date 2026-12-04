<script setup>
import { computed } from 'vue'
const props = defineProps({ text: String })
const blocks = computed(() => (props.text || '').split(String.fromCharCode(96).repeat(3)))
</script>

<template>
  <div class="markdown-content">
    <template v-for="(block, index) in blocks" :key="index">
      <pre v-if="index % 2"><code>{{ block.replace(/^[\w+-]*\r?\n/, '') }}</code></pre>
      <template v-else>
        <template v-for="(line, lineIndex) in block.split(/\r?\n/)" :key="lineIndex">
          <h3 v-if="line.startsWith('## ')">{{ line.slice(3) }}</h3>
          <h4 v-else-if="line.startsWith('### ')">{{ line.slice(4) }}</h4>
          <p v-else-if="/^[-*] /.test(line)">• {{ line.slice(2) }}</p>
          <p v-else-if="line">{{ line }}</p>
        </template>
      </template>
    </template>
  </div>
</template>
