// 链接收藏：一行一个网址，自动补全 https
export function normalizeUrl(raw) {
  const s = String(raw || '').trim()
  if (!s) return ''
  if (/^https?:\/\//i.test(s)) return s
  return 'https://' + s.replace(/^\/+/, '')
}

export function linkUrls(raw) {
  return String(raw || '')
    .split(/\r?\n/)
    .map((s) => s.trim())
    .filter(Boolean)
    .map(normalizeUrl)
}

export function normalizeUrlList(raw) {
  return linkUrls(raw).join('\n')
}

export function linkHost(raw) {
  const urls = linkUrls(raw)
  if (!urls.length) return ''
  try { return new URL(urls[0]).hostname.replace(/^www\./, '') } catch { return '' }
}
