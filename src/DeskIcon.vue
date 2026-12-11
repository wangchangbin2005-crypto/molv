<script setup lang="ts">
defineProps<{name: string}>()
</script>
<template>
  <svg class="qx-icon" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <template v-if="name==='intake' || name==='edit'">
      <path d="M13.8 3.2a1.7 1.7 0 0 1 2.4 2.4L7.4 14.4 4 15.5l1.1-3.4 8.7-8.9Z"/>
      <path d="M12.2 4.8l2.4 2.4"/>
    </template>
    <template v-else-if="name==='review' || name==='doc'">
      <path d="M5.5 2.8h6.2l3.8 3.8v10.6a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1V3.8a1 1 0 0 1 1-1Z"/>
      <path d="M11.5 2.8v4h4M7.5 10.5h5M7.5 13.5h3.6"/>
    </template>
    <template v-else-if="name==='progress' || name==='clock'">
      <circle cx="10" cy="10" r="7"/>
      <path d="M10 6.2v4l2.8 1.7"/>
    </template>
    <template v-else-if="name==='signing' || name==='clip'">
      <path d="M14.5 9.2l-5.6 5.6a3 3 0 1 1-4.2-4.2l6.4-6.4a2 2 0 1 1 2.8 2.8l-6.1 6.1a1 1 0 0 1-1.4-1.4l5.3-5.3"/>
    </template>
    <template v-else-if="name==='ledger' || name==='archive'">
      <rect x="3.2" y="3.5" width="13.6" height="13" rx="1.8"/>
      <path d="M3.2 7.5h13.6M8.2 11.2h3.6"/>
    </template>
    <template v-else-if="name==='policies' || name==='book'">
      <path d="M4.2 3.8h5a2.2 2.2 0 0 1 2.2 2.2v10.5a1.8 1.8 0 0 0-1.8-1.5H4.2V3.8Z"/>
      <path d="M15.8 3.8h-4.4a2.2 2.2 0 0 0-2.2 2.2v10.5a1.8 1.8 0 0 1 1.8-1.5h4.8V3.8Z"/>
    </template>
    <template v-else-if="name==='fulfillment' || name==='tasks'">
      <path d="M4.2 5.5l1.4 1.4 2.6-2.6M10.5 5.8h5.3M4.2 10.5l1.4 1.4 2.6-2.6M10.5 10.8h5.3M4.2 15.5l1.4 1.4 2.6-2.6M10.5 15.8h5.3"/>
    </template>
    <template v-else-if="name==='returned'">
      <path d="M7.2 6.2L3.6 9.8l3.6 3.6"/>
      <path d="M4 9.8h8.2a4 4 0 0 1 0 8H9.5"/>
    </template>
    <template v-else-if="name==='purchase'">
      <path d="M3.5 4.8h2l1.4 7.4h7.8l1.4-5.2H6.1"/>
      <circle cx="8" cy="15.4" r="1.2"/><circle cx="13.8" cy="15.4" r="1.2"/>
    </template>
    <template v-else-if="name==='service'">
      <path d="M4.2 13.8l4.2-4.2 2.8 2.8 4.6-4.6"/>
      <path d="M12.2 7.8h3.6v3.6"/>
    </template>
    <template v-else-if="name==='license'">
      <circle cx="7.5" cy="10" r="3.2"/>
      <path d="M10.7 10h6.1M14.2 10v2.5M16.5 10v2"/>
    </template>
    <template v-else-if="name==='model' || name==='spark'">
      <path d="M10 2.8l1.6 4.4 4.4 1.6-4.4 1.6-1.6 4.4-1.6-4.4-4.4-1.6 4.4-1.6L10 2.8Z"/>
    </template>
    <template v-else>
      <circle cx="10" cy="10" r="6.5"/>
    </template>
  </svg>
</template>
<style scoped>
.qx-icon { width: 17px; height: 17px; flex: none; display: inline-block; vertical-align: -3px; }
</style>
