<script setup>
import Icon from './Icon.vue'
defineProps({ icon: { type: String, default: 'dot' }, title: String, hint: String })
</script>

<template>
  <div class="empty">
    <Icon :name="icon" :size="40" />
    <div class="ax-h2">{{ title }}</div>
    <p class="ax-hint" v-if="hint">{{ hint }}</p>
    <slot />
  </div>
</template>
