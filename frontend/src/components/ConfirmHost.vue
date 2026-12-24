<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { confirmState, resolveConfirm } from '../composables/confirm'
import { skinClass, skinVars } from '../styles/skins/state'

const s = confirmState
const card = ref(null)
const confirmBtn = ref(null)
const dragY = ref(0)
let start = null

function onKey(e) {
  if (!s.open) return
  if (e.key === 'Escape') {
    e.preventDefault()
    e.stopPropagation() // 别让底下的 Sheet 跟着一起关
    resolveConfirm(false)
    return
  }
  if (e.key === 'Enter' && !e.repeat) {
    // 焦点在按钮上时交给按钮自己处理（Tab 到"取消"再回车应当是取消）
    const active = document.activeElement
    if (active && card.value?.contains(active) && active.tagName === 'BUTTON') return
    e.preventDefault()
    e.stopPropagation()
    resolveConfirm(true)
  }
}

watch(
  () => s.open,
  async (open) => {
    if (open) {
      window.addEventListener('keydown', onKey, true)
      await nextTick()
      confirmBtn.value?.focus()
    } else {
      window.removeEventListener('keydown', onKey, true)
      dragY.value = 0
      start = null
    }
  },
  { immediate: true },
)

onBeforeUnmount(() => window.removeEventListener('keydown', onKey, true))

// 触摸：整卡向下拖，松手超过阈值即取消
function onPointerDown(e) {
  if (e.pointerType !== 'touch') return
  start = { y: e.clientY, id: e.pointerId }
}
function onPointerMove(e) {
  if (!start || e.pointerId !== start.id) return
  const dy = e.clientY - start.y
  dragY.value = dy > 0 ? dy : dy * 0.25
}
function onPointerUp(e) {
  if (!start || e.pointerId !== start.id) return
  const dy = e.clientY - start.y
  start = null
  dragY.value = 0
  if (dy > 96) resolveConfirm(false)
}
</script>

<template>
  <Teleport to="body">
    <Transition name="ax-confirm">
      <div v-if="s.open && s.opts" class="ax-portal ax-confirm-portal" :class="skinClass" :style="skinVars">
        <div class="ax-backdrop" @click="resolveConfirm(false)" />
        <div
          ref="card"
          class="ax-confirm"
          :class="{ 'is-danger': s.opts.danger }"
          role="alertdialog"
          aria-modal="true"
          :aria-label="s.opts.title"
          :style="dragY ? { '--ax-drag-y': `${dragY}px`, transition: 'none' } : null"
          @pointerdown="onPointerDown"
          @pointermove="onPointerMove"
          @pointerup="onPointerUp"
          @pointercancel="onPointerUp"
        >
          <span class="ax-confirm-grip" aria-hidden="true" />
          <span class="ax-confirm-ico"><Icon :name="s.opts.icon" :size="20" /></span>
          <h2 class="ax-confirm-title">{{ s.opts.title }}</h2>
          <p v-if="s.opts.message" class="ax-confirm-msg">{{ s.opts.message }}</p>
          <div class="ax-confirm-actions">
            <button type="button" class="ax-btn" @click="resolveConfirm(false)">{{ s.opts.cancelText }}</button>
            <button
              ref="confirmBtn"
              type="button"
              class="ax-btn is-primary"
              :class="{ 'is-danger': s.opts.danger }"
              @click="resolveConfirm(true)"
            >
              {{ s.opts.confirmText }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
