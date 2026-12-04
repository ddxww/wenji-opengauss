<script setup>
defineProps({ name: String, size: { type: Number, default: 18 }, filled: Boolean })
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 24 24" :fill="filled ? 'currentColor' : 'none'" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <template v-if="name === 'trail'"><circle cx="11.4" cy="12.5" r="7.15"/><path d="M1.7 18.8c3.6-.4 6-4.1 9.7-5.9 2.9-1.4 5.8-.5 8.3-2.1 1.2-.8 1.9-1.7 2.4-2.8"/><circle cx="21.8" cy="5.1" r="1.5"/></template>
    <template v-else-if="name === 'spark'"><path d="M12 2.8c.6 3.7 2.5 5.6 6.2 6.2-3.7.6-5.6 2.5-6.2 6.2C11.4 11.5 9.5 9.6 5.8 9 9.5 8.4 11.4 6.5 12 2.8Z"/><path d="M5 14c.3 2 1.4 3.1 3.4 3.4-2 .3-3.1 1.4-3.4 3.4-.3-2-1.4-3.1-3.4-3.4 2-.3 3.1-1.4 3.4-3.4Z"/></template>
    <template v-else-if="name === 'grid'"><rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/></template>
    <template v-else-if="name === 'file'"><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h5M9 12h6M9 16h6"/></template>
    <template v-else-if="name === 'fileCheck'"><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h5M9 15l2 2 4-5"/></template>
    <template v-else-if="name === 'fileClock'"><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h5"/><circle cx="15.5" cy="17.5" r="4.5"/><path d="M15.5 15.5v2.3l1.5.8"/></template>
    <template v-else-if="name === 'chart'"><rect x="3" y="11" width="4" height="9" rx="1.2" fill="currentColor" stroke="none"/><rect x="10" y="4" width="4" height="16" rx="1.2" fill="currentColor" stroke="none"/><rect x="17" y="8" width="4" height="12" rx="1.2" fill="currentColor" stroke="none"/></template>
    <template v-else-if="name === 'folder'"><path d="M3 6.5h7l2 2h9v10.5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></template>
    <template v-else-if="name === 'plus'"><path d="M12 5v14M5 12h14"/></template>
    <template v-else-if="name === 'settings'"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.6v-.2h4V3a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z"/></template>
    <template v-else-if="name === 'search'"><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></template>
    <template v-else-if="name === 'tag'"><path d="M20 13 13 20l-9-9V4h7z"/><circle cx="8.5" cy="8.5" r="1"/></template>
    <template v-else-if="name === 'sort'"><path d="M8 7h10M8 12h7M8 17h4M4 5v14m0 0-2-2m2 2 2-2"/></template>
    <template v-else-if="name === 'star'"><path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9z"/></template>
    <template v-else-if="name === 'copy'"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></template>
    <template v-else-if="name === 'more'"><circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/></template>
    <template v-else-if="name === 'clock'"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></template>
    <template v-else-if="name === 'calendar'"><rect x="4" y="6" width="16" height="14" rx="2"/><path d="M8 4v4m8-4v4M4 10h16"/></template>
    <template v-else-if="name === 'chevron'"><path d="m8 10 4 4 4-4"/></template>
    <template v-else-if="name === 'close'"><path d="m6 6 12 12M18 6 6 18"/></template>
    <template v-else-if="name === 'check'"><path d="m5 12 4 4L19 6"/></template>
    <template v-else-if="name === 'eye'"><path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z"/><circle cx="12" cy="12" r="2.5"/></template>
    <template v-else-if="name === 'logout'"><path d="M10 5H5v14h5M14 8l4 4-4 4M18 12H9"/></template>
  </svg>
</template>
