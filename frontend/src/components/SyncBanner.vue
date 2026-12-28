<script setup>
import Icon from './Icon.vue'
import { status, triggerSync } from '../composables/offline'

async function retry() {
  await triggerSync()
}
</script>

<template>
  <div v-if="status.syncing || status.pending > 0" class="sync-banner" role="status">
    <Icon name="refresh" :size="14" :class="{ 'is-spin': status.syncing }" />
    <span class="sync-text">
      <template v-if="status.syncing">正在同步 {{ status.pending }} 条本机改动…</template>
      <template v-else>
        {{ status.online ? '' : '离线 · ' }}{{ status.pending }} 条改动已存本机，联网后自动同步
        <small v-if="status.lastError" class="sync-err">（{{ status.lastError }}）</small>
      </template>
    </span>
    <button type="button" class="sync-btn" :disabled="status.syncing || !status.online" @click="retry">
      立即同步
    </button>
  </div>
</template>

<style scoped>
.sync-banner {
  position: sticky;
  top: 0;
  z-index: 25;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 14px;
  background: color-mix(in srgb, var(--ax-accent-soft) 92%, var(--ax-bg));
  border-bottom: 1px solid var(--ax-line);
  color: var(--ax-fg);
  font-size: 12.5px;
  pointer-events: auto;
}
.sync-text { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.sync-err { color: var(--ax-danger); }
.sync-btn {
  flex: none;
  padding: 3px 9px;
  border: 1px solid var(--ax-line-strong);
  border-radius: var(--ax-radius-sm);
  background: var(--ax-surface);
  color: var(--ax-accent);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.sync-btn:disabled { opacity: .55; cursor: default; }
.is-spin { animation: sync-spin 1s linear infinite; }
@keyframes sync-spin { to { transform: rotate(360deg); } }
</style>
