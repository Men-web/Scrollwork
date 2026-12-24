/**
 * 自绘确认框，替代浏览器原生 confirm()。
 * 用法：if (!(await confirmDialog({ title, message, danger }))) return
 * 原生弹窗会阻塞线程、样式跟皮肤走不通，手机上也无法下滑关闭，这里统一换成皮肤内的对话框。
 */
import { reactive, readonly } from 'vue'

const state = reactive({ open: false, opts: null })
let resolver = null

function normalize(options) {
  const o = typeof options === 'string' ? { message: options } : { ...(options || {}) }
  const danger = o.danger !== false // 默认按危险操作（删除类）处理
  return {
    title: o.title || (danger ? '确认删除' : '确认操作'),
    message: o.message || '',
    confirmText: o.confirmText || (danger ? '删除' : '确认'),
    cancelText: o.cancelText || '取消',
    danger,
    icon: o.icon || (danger ? 'trash' : 'sparkle'),
  }
}

export function confirmDialog(options) {
  // 同一时刻只留一个确认框：上一个按"取消"结算，避免叠弹
  if (resolver) {
    const prev = resolver
    resolver = null
    prev(false)
  }
  state.opts = normalize(options)
  state.open = true
  return new Promise((resolve) => {
    resolver = resolve
  })
}

export function resolveConfirm(value) {
  if (!state.open) return
  state.open = false
  const done = resolver
  resolver = null
  if (done) done(!!value)
}

export const confirmState = readonly(state)
