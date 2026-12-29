<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { lightbox, closeLightbox, stepLightbox } from '../composables/lightbox'
import { skinClass, skinVars } from '../styles/skins/state'

const lb = lightbox
const zoom = ref(1)
const pan = ref({ x: 0, y: 0 })
const drag = ref({ x: 0, y: 0, active: false })
let start = null
let lastTap = 0

const current = computed(() => lb.items[lb.index] || '')
const many = computed(() => lb.items.length > 1)

function reset() {
  zoom.value = 1
  pan.value = { x: 0, y: 0 }
  drag.value = { x: 0, y: 0, active: false }
  start = null
}

watch(() => [lb.open, lb.index], ([open]) => {
  reset()
  if (open) window.addEventListener('keydown', onKey, true)
  else window.removeEventListener('keydown', onKey, true)
})

function onKey(e) {
  if (!lb.open) return
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closeLightbox() }
  else if (e.key === 'ArrowRight') { e.preventDefault(); stepLightbox(1) }
  else if (e.key === 'ArrowLeft') { e.preventDefault(); stepLightbox(-1) }
}

onBeforeUnmount(() => window.removeEventListener('keydown', onKey, true))

function toggleZoom() {
  if (zoom.value > 1) { reset(); return }
  zoom.value = 2
}

// 触摸：未放大时左右滑切换、向下拉关闭；放大后拖动平移
function onDown(e) {
  if (e.pointerType === 'mouse' && e.button !== 0) return
  start = { x: e.clientX, y: e.clientY, id: e.pointerId, pan: { ...pan.value } }
  drag.value = { x: 0, y: 0, active: true }
}
function onMove(e) {
  if (!start || e.pointerId !== start.id) return
  const dx = e.clientX - start.x
  const dy = e.clientY - start.y
  if (zoom.value > 1) {
    pan.value = { x: start.pan.x + dx, y: start.pan.y + dy }
  } else {
    drag.value = { x: dx, y: dy, active: true }
  }
}
function onUp(e) {
  if (!start || e.pointerId !== start.id) return
  const dx = e.clientX - start.x
  const dy = e.clientY - start.y
  start = null
  const moved = Math.hypot(dx, dy)
  if (zoom.value > 1) return
  drag.value = { x: 0, y: 0, active: false }
  if (dy > 96 && Math.abs(dy) > Math.abs(dx)) { closeLightbox(); return }
  if (many.value && Math.abs(dx) > 36 && Math.abs(dx) > Math.abs(dy)) stepLightbox(dx < 0 ? 1 : -1)
  // 双击/双点放大
  if (moved < 8) {
    const now = Date.now()
    if (now - lastTap < 300) { toggleZoom(); lastTap = 0 } else lastTap = now
  }
}

const imgStyle = computed(() => ({
  transform: `translate(${pan.value.x + drag.value.x}px, ${pan.value.y + drag.value.y}px) scale(${zoom.value})`,
  transition: drag.value.active || start ? 'none' : `transform var(--ax-dur-slow) var(--ax-ease-out)`,
  cursor: zoom.value > 1 ? 'grab' : 'zoom-in',
}))
</script>

<template>
  <Teleport to="body">
    <Transition name="ax-fade">
      <div v-if="lb.open" class="ax-portal ax-lb-portal" :class="skinClass" :style="skinVars">
        <div class="ax-backdrop" @click="closeLightbox" />
        <figure
          class="ax-lb-figure"
          @pointerdown="onDown"
          @pointermove="onMove"
          @pointerup="onUp"
          @pointercancel="onUp"
        >
          <img :src="current" alt="大图" :style="imgStyle" draggable="false" />
        </figure>
        <button v-if="many" type="button" class="ax-lb-nav is-prev" aria-label="上一张" @click.stop="stepLightbox(-1)">
          <Icon name="left" :size="22" />
        </button>
        <button v-if="many" type="button" class="ax-lb-nav is-next" aria-label="下一张" @click.stop="stepLightbox(1)">
          <Icon name="right" :size="22" />
        </button>
        <div class="ax-lb-bar">
          <span class="ax-lb-name">{{ lb.name || '' }}</span>
          <span v-if="many" class="ax-meta">{{ lb.index + 1 }} / {{ lb.items.length }}</span>
          <button v-if="many" type="button" class="ax-icon-btn" aria-label="上一张" @click="stepLightbox(-1)">
            <Icon name="left" :size="16" />
          </button>
          <button v-if="many" type="button" class="ax-icon-btn" aria-label="下一张" @click="stepLightbox(1)">
            <Icon name="right" :size="16" />
          </button>
          <button type="button" class="ax-icon-btn" aria-label="关闭" @click="closeLightbox">
            <Icon name="x" :size="16" />
          </button>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
