<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { skinClass, skinVars } from '../styles/skins/state'

const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, default: '' },
  side: { type: String, default: 'right' },
  wide: { type: Boolean, default: false }
})
const emit = defineEmits(['close'])
const panel = ref(null)
const head = ref(null)
const offset = ref(0)
const axis = ref('y')
let start = null

const isNarrow = () =>
  typeof window !== 'undefined' && window.matchMedia('(max-width: 900px)').matches

function onKeydown(event) {
  if (!props.open) return
  if (event.key === 'Escape') {
    event.stopPropagation()
    emit('close')
    return
  }
  if (event.key !== 'Tab' || !panel.value) return
  const nodes = [
    ...panel.value.querySelectorAll(
      'a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'
    )
  ].filter((node) => node.offsetParent !== null)
  if (!nodes.length) return
  const first = nodes[0]
  const last = nodes[nodes.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

watch(
  () => props.open,
  async (open) => {
    if (open) {
      document.addEventListener('keydown', onKeydown, true)
      document.body.style.overflow = 'hidden'
      await nextTick()
      const target =
        panel.value?.querySelector('[data-autofocus]') || panel.value?.querySelector('input, textarea, button')
      target?.focus()
    } else {
      document.removeEventListener('keydown', onKeydown, true)
      document.body.style.overflow = ''
      offset.value = 0
      start = null
    }
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown, true)
  document.body.style.overflow = ''
})

// ---- 触摸：抓住标题栏往外拖，松手关闭 ----
// 窄屏下左右抽屉会变成底部抽屉，所以左右侧在窄屏按"向下拉"处理。
function dragAxis() {
  if (props.side === 'right' || props.side === 'left') return isNarrow() ? 'y' : 'x'
  return 'y'
}
function onHeadDown(e) {
  if (e.pointerType !== 'touch') return
  axis.value = dragAxis()
  start = { x: e.clientX, y: e.clientY, pid: e.pointerId, t: Date.now(), sign: props.side === 'left' ? -1 : 1 }
  head.value?.setPointerCapture?.(e.pointerId)
}
function onHeadMove(e) {
  if (!start || start.pid !== e.pointerId) return
  const raw = axis.value === 'x' ? (e.clientX - start.x) * start.sign : e.clientY - start.y
  offset.value = raw > 0 ? raw : raw * 0.2 // 往回拖有阻尼
}
function onHeadUp(e) {
  if (!start || start.pid !== e.pointerId) return
  const raw = axis.value === 'x' ? (e.clientX - start.x) * start.sign : e.clientY - start.y
  const velocity = raw / Math.max(1, Date.now() - start.t)
  start = null
  offset.value = 0
  if (raw > 96 || (raw > 40 && velocity > 0.5)) emit('close')
}

const panelStyle = computed(() => {
  if (!offset.value) return null
  const o = offset.value
  if (props.side === 'center') {
    return { transform: `translate(-50%, calc(-50% + ${o}px))`, transition: 'none' }
  }
  return axis.value === 'x'
    ? { transform: `translateX(${o}px)`, transition: 'none' }
    : { transform: `translateY(${o}px)`, transition: 'none' }
})
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="ax-portal" :class="skinClass" :style="skinVars">
      <div class="ax-backdrop" @click="emit('close')"></div>
      <section
        ref="panel"
        class="ax-sheet"
        :class="[`is-${side}`, { 'is-wide': wide }]"
        :style="panelStyle"
        role="dialog"
        aria-modal="true"
        :aria-label="title"
      >
        <header
          ref="head"
          class="ax-sheet-head"
          @pointerdown="onHeadDown"
          @pointermove="onHeadMove"
          @pointerup="onHeadUp"
          @pointercancel="onHeadUp"
        >
          <span class="ax-sheet-grip" aria-hidden="true" />
          <h2 class="ax-sheet-title">{{ title }}</h2>
          <div class="ax-sheet-actions"><slot name="actions" /></div>
          <button type="button" class="ax-icon-btn" aria-label="关闭" @click="emit('close')">
            <Icon name="x" />
          </button>
        </header>
        <div class="ax-sheet-body"><slot /></div>
        <footer v-if="$slots.footer" class="ax-sheet-foot"><slot name="footer" /></footer>
      </section>
    </div>
  </Teleport>
</template>
