import { reactive, readonly } from 'vue'

const state = reactive({ open: false, items: [], index: 0, name: '' })

/** 打开大图。urls 可以是单个地址，也可以是地址数组（带左右切换）。 */
export function openLightbox(urls, index = 0, name = '') {
  const items = (Array.isArray(urls) ? urls : [urls]).filter(Boolean)
  if (!items.length) return
  state.items = items
  state.index = Math.min(Math.max(index, 0), items.length - 1)
  state.name = name
  state.open = true
}

export function closeLightbox() {
  state.open = false
}

export function stepLightbox(delta) {
  if (!state.open || state.items.length < 2) return
  state.index = (state.index + delta + state.items.length) % state.items.length
}

export const lightbox = readonly(state)
