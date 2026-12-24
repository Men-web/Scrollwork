<script setup>
// 通用锚定浮层：给自绘下拉、日期选择用。
// 不用原生 <select>/<input type="date">：手机上它们会拉起浏览器全屏选择器，样式也跟皮肤对不上。
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { skinClass, skinVars } from '../styles/skins/state'

const props = defineProps({
  open: { type: Boolean, default: false },
  anchor: { type: Object, default: null }, // 触发元素的 DOM 节点
  minWidth: { type: Number, default: 176 },
  maxHeight: { type: Number, default: 300 },
})
const emit = defineEmits(['close'])

const pop = ref(null)
const pos = ref({ left: 0, top: 0, bottom: null, width: 0, maxH: 280 })

function place() {
  const el = props.anchor
  if (!el) return
  const r = el.getBoundingClientRect()
  const vw = window.innerWidth
  const vh = window.innerHeight
  const width = Math.min(Math.max(r.width, props.minWidth), vw - 16)
  const left = Math.max(8, Math.min(r.left, vw - width - 8))
  const below = vh - r.bottom - 10
  const above = r.top - 10
  const up = below < 200 && above > below
  pos.value = {
    left,
    width,
    maxH: Math.max(150, Math.min(props.maxHeight, up ? above : below)),
    top: up ? null : r.bottom + 6,
    bottom: up ? vh - r.top + 6 : null,
  }
}

function onKey(e) {
  if (e.key !== 'Escape') return
  e.preventDefault()
  e.stopPropagation() // 别让底下的 Sheet 跟着一起关
  emit('close')
}

function onOutside(e) {
  if (pop.value?.contains(e.target) || props.anchor?.contains(e.target)) return
  emit('close')
}

watch(
  () => props.open,
  async (open) => {
    if (open) {
      await nextTick()
      place()
      window.addEventListener('scroll', place, true)
      window.addEventListener('resize', place)
      window.addEventListener('pointerdown', onOutside, true)
      window.addEventListener('keydown', onKey, true)
    } else {
      window.removeEventListener('scroll', place, true)
      window.removeEventListener('resize', place)
      window.removeEventListener('pointerdown', onOutside, true)
      window.removeEventListener('keydown', onKey, true)
    }
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  window.removeEventListener('scroll', place, true)
  window.removeEventListener('resize', place)
  window.removeEventListener('pointerdown', onOutside, true)
  window.removeEventListener('keydown', onKey, true)
})
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="ax-portal ax-pop-portal" :class="skinClass" :style="skinVars">
      <div
        ref="pop"
        class="ax-pop"
        :style="{
          left: `${pos.left}px`,
          top: pos.top === null ? 'auto' : `${pos.top}px`,
          bottom: pos.bottom === null ? 'auto' : `${pos.bottom}px`,
          width: `${pos.width}px`,
          maxHeight: `${pos.maxH}px`,
        }"
      >
        <slot />
      </div>
    </div>
  </Teleport>
</template>
