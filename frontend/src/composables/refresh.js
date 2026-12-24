import { onUnmounted } from 'vue'

/**
 * 下拉刷新登记表：视图在 setup 里登记自己的重载函数，
 * 外壳（App.vue）负责手势，松手时统一调用。
 */
const handlers = new Set()

export function useRefresh(fn) {
  if (typeof fn !== 'function') return
  handlers.add(fn)
  onUnmounted(() => handlers.delete(fn))
}

export async function runRefresh() {
  const jobs = [...handlers].map((fn) => {
    try {
      return Promise.resolve(fn())
    } catch {
      return Promise.resolve()
    }
  })
  await Promise.allSettled(jobs)
}
