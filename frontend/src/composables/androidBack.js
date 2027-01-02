// 安卓返回键/全面屏手势：先关弹窗，再退回上一级；只在根页面交还原生退出。
const ROOT_PATHS = new Set(['/today', '/diary', '/favorites', '/ledger', '/todos', '/chat', '/settings', '/screen-time'])

export function handleAndroidBack(router) {
  // 1. 最上层弹窗 / 抽屉 / 大图：触发 Escape 关闭（各组件已监听）
  if (document.querySelector('.ax-confirm-portal, .ax-sheet, .ax-lb-portal')) {
    // 从 body 派发，才能依次经过 window / document 上各弹窗的捕获监听
    ;(document.body || document.documentElement).dispatchEvent(
      new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true })
    )
    return true
  }

  const cur = router.currentRoute.value
  // 2. 应用内有上一级就退回上一级（含日记/收藏详情的编辑态，离开守卫负责保存或提示）
  const back = router.options.history.state?.back
  if (typeof back === 'string' && back.startsWith('/')) {
    router.back()
    return true
  }

  // 3. 直接打开详情页（无历史记录）时退回对应列表
  if (cur.path.startsWith('/favorites/')) { router.replace('/favorites'); return true }
  if (cur.path.startsWith('/diary/')) { router.replace('/diary'); return true }
  if (!ROOT_PATHS.has(cur.path)) { router.replace('/today'); return true }

  // 4. 已在根页面，交给原生退出
  return false
}
