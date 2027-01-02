// 屏幕使用时间：原生 Capacitor 插件封装（仅安卓 App 内可用）
// 测试时可用 window.__mockUsage 注入假数据，不影响生产逻辑
import { Capacitor } from '@capacitor/core'

function plugin() {
  return (typeof window !== 'undefined' && window.__mockUsage)
    ? window.__mockUsage
    : (Capacitor.isNativePlatform() ? Capacitor.Plugins?.UsageStats : null)
}

export function isNative() {
  return !!plugin() && (!!window.__mockUsage || Capacitor.isNativePlatform())
}

export async function isGranted() {
  const p = plugin()
  if (!p) return false
  if (p.isGranted) {
    const r = await p.isGranted()
    return !!r?.granted
  }
  return !!p.granted
}

export async function openSettings() {
  const p = plugin()
  if (!p) return
  if (p.openSettings) return p.openSettings()
  if (p.opened !== undefined) p.opened = true
}

export async function getUsage(range = 'day') {
  const p = plugin()
  if (!p) return { range, granted: false, total_ms: 0, buckets: [], items: [] }
  if (p.getUsage) return p.getUsage({ range })
  const data = p.dataByRange?.[range] || p.data || {}
  return { range, granted: !!p.granted, total_ms: 0, buckets: [], items: [], ...data }
}

export async function getWidgetRange() {
  const p = plugin()
  if (!p) return 'day'
  if (p.getWidgetRange) {
    const r = await p.getWidgetRange()
    return r?.range === 'week' ? 'week' : 'day'
  }
  return p.widgetRange === 'week' ? 'week' : 'day'
}

export async function setWidgetRange(range) {
  const r = range === 'week' ? 'week' : 'day'
  const p = plugin()
  if (!p) return r
  if (p.setWidgetRange) {
    const res = await p.setWidgetRange({ range: r })
    return res?.range || r
  }
  p.widgetRange = r
  return r
}

export function fmtDuration(ms) {
  const m = Math.round((ms || 0) / 60000)
  if (m < 1) return ms > 0 ? '<1分' : '0分'
  const h = Math.floor(m / 60), rest = m % 60
  return h > 0 ? (rest ? `${h}小时${rest}分` : `${h}小时`) : `${rest}分`
}

export function sparkline(parts = []) {
  const levels = '▁▂▃▄▅▆▇█'
  const max = Math.max(1, ...parts)
  return parts.map((v) => (v > 0 ? levels[Math.max(0, Math.min(7, Math.ceil(v * 8 / max) - 1))] : '·')).join(' ')
}
