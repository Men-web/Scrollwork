<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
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
    }
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown, true)
  document.body.style.overflow = ''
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
        role="dialog"
        aria-modal="true"
        :aria-label="title"
      >
        <header class="ax-sheet-head">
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
