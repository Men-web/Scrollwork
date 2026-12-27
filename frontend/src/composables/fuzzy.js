// 纯原生模糊搜索与高亮：支持空格分隔多词、顺序子序列匹配、大小写不敏感。
// 与后端 app/api 中的 fuzzy_match 保持同一规则，不引入任何第三方依赖。

export function tokenize(query) {
  return String(query || '').trim().toLowerCase().split(/\s+/).filter(Boolean)
}

// 连续子串优先，否则按字符顺序 subsequence 匹配（不必相邻）
function tokenPositions(textLower, token) {
  const exact = textLower.indexOf(token)
  if (exact >= 0) {
    return Array.from({ length: token.length }, (_, i) => exact + i)
  }
  const pos = []
  let j = 0
  for (let i = 0; i < textLower.length && j < token.length; i++) {
    if (textLower[i] === token[j]) { pos.push(i); j++ }
  }
  return j === token.length ? pos : null
}

export function fuzzyMatch(text, query) {
  const tokens = tokenize(query)
  if (!tokens.length) return true
  const lower = String(text || '').toLowerCase()
  return tokens.every((t) => tokenPositions(lower, t) !== null)
}

// 返回 [{ text, hit }]，用于模板直接渲染 <mark>，无需 v-html
export function highlightParts(text, query) {
  const raw = String(text || '')
  const tokens = tokenize(query)
  if (!tokens.length) return [{ text: raw, hit: false }]
  const lower = raw.toLowerCase()
  const hits = new Set()
  for (const t of tokens) {
    const pos = tokenPositions(lower, t)
    if (pos) pos.forEach((i) => hits.add(i))
  }
  if (!hits.size) return [{ text: raw, hit: false }]
  const parts = []
  let buf = ''
  let cur = hits.has(0)
  for (let i = 0; i < raw.length; i++) {
    const hit = hits.has(i)
    if (hit !== cur) {
      if (buf) parts.push({ text: buf, hit: cur })
      buf = ''
      cur = hit
    }
    buf += raw[i]
  }
  if (buf) parts.push({ text: buf, hit: cur })
  return parts
}

// 搜索态下把命中词附近的片段取出来展示，避免关键词落在摘要截断之后
export function snippet(text, query, max = 100) {
  const raw = String(text || '')
  if (raw.length <= max) return raw
  const tokens = tokenize(query)
  const lower = raw.toLowerCase()
  let at = -1
  for (const t of tokens) {
    const p = lower.indexOf(t)
    if (p >= 0 && (at < 0 || p < at)) at = p
  }
  if (at < 0) return raw.slice(0, max)
  const start = Math.max(0, at - 24)
  return (start > 0 ? '…' : '') + raw.slice(start, start + max)
}

// 字数口径：去掉图片 Markdown 与所有空白后的字符数
export function charCount(text) {
  return String(text || '').replace(/!\[[^\]]*\]\([^)]+\)/g, '').replace(/\s+/g, '').length
}
