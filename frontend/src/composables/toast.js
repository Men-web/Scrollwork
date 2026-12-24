import { reactive, readonly } from 'vue'

const state = reactive({ items: [] })
let seq = 0

export function pushToast(message, type = 'info', timeout = 3200) {
  const id = ++seq
  state.items.push({ id, message, type, timeout })
  if (timeout) setTimeout(() => dismissToast(id), timeout)
  return id
}

export function dismissToast(id) {
  const i = state.items.findIndex((t) => t.id === id)
  if (i >= 0) state.items.splice(i, 1)
}

export const toasts = readonly(state)

export const installToast = {
  install(app) {
    app.config.globalProperties.$toast = pushToast
  },
}

// 统一把 API 错误转成可读 toast
export function notifyError(err) {
  pushToast(err?.message || '操作失败', 'error')
}
