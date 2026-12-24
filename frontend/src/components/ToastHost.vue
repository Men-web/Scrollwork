<script setup>
import Icon from './Icon.vue'
import { skinClass, skinVars } from '../styles/skins/state'
import { toasts, dismissToast } from '../composables/toast'

const ICON = { success: 'check', error: 'x', info: 'sparkle' }

// 触摸：向上或向右甩出去即关闭
let start = null

function onDown(e, toastId) {
  if (e.pointerType !== 'touch') return
  start = { toastId, pid: e.pointerId, x: e.clientX, y: e.clientY, el: e.currentTarget, moved: 0 }
}
function onMove(e) {
  if (!start || start.pid !== e.pointerId) return
  const dx = e.clientX - start.x
  const dy = Math.min(0, e.clientY - start.y)
  start.moved = Math.max(start.moved, Math.hypot(dx, dy))
  start.el.style.transition = 'none'
  start.el.style.transform = `translate(${dx}px, ${dy}px)`
  start.el.style.opacity = String(Math.max(0, 1 - start.moved / 160))
}
function onUp() {
  if (!start) return
  const { el, moved, toastId } = start
  start = null
  el.style.transition = ''
  el.style.transform = ''
  el.style.opacity = ''
  if (moved > 56) dismissToast(toastId)
}
</script>

<template>
  <Teleport to="body">
    <div class="ax-portal ax-toast-portal" :class="skinClass" :style="skinVars">
      <div class="ax-toast-stack">
        <TransitionGroup name="ax-toast">
          <div
            v-for="t in toasts.items"
            :key="t.id"
            class="ax-toast"
            :class="`is-${t.type}`"
            :data-id="t.id"
            role="status"
            @pointerdown="onDown($event, t.id)"
            @pointermove="onMove"
            @pointerup="onUp"
            @pointercancel="onUp"
            @click="dismissToast(t.id)"
          >
            <span class="ax-toast-ico"><Icon :name="ICON[t.type] || 'sparkle'" :size="14" /></span>
            <span class="ax-toast-msg">{{ t.message }}</span>
            <i v-if="t.timeout" class="ax-toast-bar" :style="{ animationDuration: `${t.timeout}ms` }" />
          </div>
        </TransitionGroup>
      </div>
    </div>
  </Teleport>
</template>
