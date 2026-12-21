<script setup>
import { skinClass, skinVars } from '../styles/skins/state'
import { toasts, dismissToast } from '../composables/toast'
</script>

<template>
  <Teleport to="body">
    <div class="ax-portal" :class="skinClass" :style="skinVars">
      <TransitionGroup name="ax-toast">
        <div
          v-for="t in toasts.items"
          :key="t.id"
          class="ax-toast"
          :class="`is-${t.type}`"
          role="status"
          @click="dismissToast(t.id)"
        >{{ t.message }}</div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>
