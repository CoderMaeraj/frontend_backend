<template>
  <span class="ticks" :class="status" :title="label" :aria-label="label" role="img">
    <Check v-if="status === 'sent'" />
    <CheckCheck v-else />
  </span>
</template>

<script setup>
// Receipt on the sender's own messages: one grey tick = sent, two grey = delivered, two blue = read.
import { computed } from 'vue'
import { Check, CheckCheck } from '@lucide/vue'

const props = defineProps({ status: { type: String, default: 'sent' } })
const label = computed(() => ({ sent: 'Sent', delivered: 'Delivered', read: 'Read' })[props.status] || 'Sent')
</script>

<style scoped>
.ticks { display: inline-flex; vertical-align: -3px; margin-left: 4px; color: inherit; opacity: 0.85; transition: color 0.3s, opacity 0.3s; }
.ticks svg { width: 15px; height: 15px; stroke-width: 2.4; }
/* read: solid blue on a small white chip, so it stands out on the gold message bubble */
.ticks.read { color: #1a73e8; opacity: 1; background: #fff; border-radius: 6px; padding: 0 2px; }
</style>
