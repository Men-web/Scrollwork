/**
 * 统一请求层（D117 硬约束）：全应用只走这里，禁止组件里散落 fetch/axios。
 * - 相对路径 /api，开发期由 vite 代理，生产同域部署
 * - 统一错误体 {code,message,detail} → 抛 ApiError
 * - 仅 JSON 与 multipart 两种，不混用
 * - 日记 / 收藏 / 代办 / 图片走离线兜底：网络不佳先存本机，联网自动同步
 */
import { pushToast } from '../composables/toast'
import {
  initOffline, isTransient, ready, status, setCache, view,
  recordQuery, favoriteQuery, todoQuery, recordsStats, findInView, enqueueWrite,
  triggerSync, offlineImageRef, flushPersist,
} from '../composables/offline'

export class ApiError extends Error {
  constructor(code, message, detail, status) {
    super(message)
    this.code = code
    this.detail = detail
    this.status = status
  }
}

async function parse(resp) {
  if (resp.status === 204) return null
  const text = await resp.text()
  if (!text) return null
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}

async function request(method, path, { body, query, form, headers, timeout } = {}) {
  const url = new URL(path, window.location.origin)
  if (query) {
    Object.entries(query).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') url.searchParams.append(k, String(v))
    })
  }

  const opts = { method, headers: { ...(headers || {}) } }
  if (form) {
    opts.body = form // FormData，浏览器自动带 boundary
  } else if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(body)
  }

  // 弱网下 fetch 可能一直挂着不返回，用户以为「点保存没反应」而反复点
  // 给请求加超时，超时按网络异常处理，交给离线队列兜底
  const ms = timeout ?? (form ? 90000 : 25000)
  const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null
  let timer = null
  if (ctrl) {
    timer = setTimeout(() => ctrl.abort(), ms)
    opts.signal = ctrl.signal
  }

  let resp
  try {
    resp = await fetch(url.pathname + url.search, opts)
  } catch (e) {
    throw new ApiError('NETWORK_ERROR', '无法连接后端服务，请确认已启动。', null, 0)
  } finally {
    if (timer) clearTimeout(timer)
  }

  const data = await parse(resp)
  if (!resp.ok) {
    const code = data?.code || `HTTP_${resp.status}`
    const message = data?.message || `请求失败（${resp.status}）`
    if (resp.status === 401 && code === 'UNAUTHORIZED') {
      window.dispatchEvent(new CustomEvent('va-unauthorized'))
    }
    throw new ApiError(code, message, data?.detail || null, resp.status)
  }
  return data
}

export const api = {
  get: (path, query) => request('GET', path, { query }),
  post: (path, body) => request('POST', path, { body }),
  patch: (path, body) => request('PATCH', path, { body }),
  delete: (path) => request('DELETE', path),
  upload: (path, formData) => request('POST', path, { form: formData }),
}

let offlineHinted = false
function noteOffline() {
  if (!offlineHinted) {
    offlineHinted = true
    pushToast('网络不佳，已切换本机保存；联网后自动同步', 'info', 5000)
  }
}
function noteOnline() { offlineHinted = false }

function tmpId(prefix) {
  return `tmp_${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
}

async function offlineWrite(kind, op, id, body) {
  await ready
  const target = op === 'create' ? (id || tmpId(kind === 'record' ? 'r' : kind === 'tag' ? 't' : kind === 'todo' ? 'td' : 'f')) : id
  const local = enqueueWrite(kind, op, target, body)
  if (op === 'create' && !local) return null
  await flushPersist()
  // 同步放后台，不阻塞保存按钮：弱网下若 await 同步，界面会像「点保存没反应」，
  // 用户反复点就会生成多条重复记录
  triggerSync({ quiet: true })
  if (status.pending > 0) noteOffline()
  return op === 'delete' ? null : findInView(kind, target) || local
}

// 图片上传到静态资源（对话/日记/收藏/头像共用）
// 大图先在浏览器压缩，文件名统一 ASCII，避免手机原图超限或反代因文件名/大请求报 400
const SAFE_EXTS = new Set(['jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'avif', 'heic', 'heif'])
function safeImageName(file, compressed) {
  const raw = String(file?.name || 'img')
  const ext = (raw.split('.').pop() || '').toLowerCase()
  const safeExt = compressed ? 'jpg' : (SAFE_EXTS.has(ext) ? ext : 'jpg')
  return `img_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}.${safeExt}`
}

async function compressIfNeeded(file) {
  const limit = 6 * 1024 * 1024
  if (file.size <= limit) return { file, compressed: false }
  if (!/^image\//.test(file.type) || /heic|heif|svg|tiff/i.test(file.type)) return { file, compressed: false }
  try {
    const bitmap = await createImageBitmap(file)
    const maxSide = 1920
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height))
    const w = Math.max(1, Math.round(bitmap.width * scale))
    const h = Math.max(1, Math.round(bitmap.height * scale))
    const canvas = document.createElement('canvas')
    canvas.width = w
    canvas.height = h
    const ctx = canvas.getContext('2d')
    ctx.drawImage(bitmap, 0, 0, w, h)
    if (bitmap.close) bitmap.close()
    // 某些格式（HEIC/EXIF 旋转等）在 WebView 里会解码成全透明空白画布，
    // 抽样若全透明则放弃压缩、原样上传，避免存进一条空白图
    const pts = [[0, 0], [w - 1, 0], [0, h - 1], [w - 1, h - 1], [w >> 1, h >> 1], [w >> 1, h >> 2], [w >> 1, (h * 3) >> 2]]
    let hasPixel = false
    for (const [x, y] of pts) {
      try { if (ctx.getImageData(x, y, 1, 1).data[3] > 0) { hasPixel = true; break } } catch { hasPixel = true; break }
    }
    if (!hasPixel) {
      canvas.width = 0; canvas.height = 0
      return { file, compressed: false }
    }
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.82))
    canvas.width = 0; canvas.height = 0 // 及时释放手机 WebView 内存
    if (blob && blob.size < file.size) {
      return { file: new File([blob], 'photo.jpg', { type: 'image/jpeg' }), compressed: true }
    }
  } catch { /* 解码失败则原样上传，由后端报错提示 */ }
  return { file, compressed: false }
}

async function uploadImageWithRetry(fd) {
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      return await api.upload('/api/uploads/images', fd)
    } catch (e) {
      // 弱网断流常表现为 Apache 400（HTTP_400）或 502/503/504；业务 400（超限）不重试
      const retryable = e?.code === 'HTTP_400' || isTransient(e) || [502, 503, 504].includes(e?.status)
      if (attempt === 2 || !retryable) throw e
      await new Promise((resolve) => setTimeout(resolve, 400 * (attempt + 1)))
    }
  }
}

export const imagesApi = {
  upload: async (file) => {
    const { file: prepared, compressed } = await compressIfNeeded(file)
    const fd = new FormData()
    fd.append('image', prepared, safeImageName(file, compressed))
    try {
      const r = await uploadImageWithRetry(fd)
      noteOnline()
      return r.url
    } catch (e) {
      if (!isTransient(e)) throw e
      if (prepared.size > 20 * 1024 * 1024) {
        throw new ApiError('OFFLINE_IMAGE_TOO_LARGE', '图片过大，离线暂无法暂存，请联网后再添加', null, 0)
      }
      const ref = await offlineImageRef(prepared)
      noteOffline()
      pushToast('图片已暂存本机，联网后自动上传', 'info', 4200)
      return ref
    }
  },
}


// ---- 领域 API：集中在此，视图只调这些方法，不拼路径 ----
// 数据导入：Echo 备份 ZIP / 可话「我的动态」文件夹或 ZIP（只导日记）
export const importApi = {
  run: (source, files, dryRun) => {
    const fd = new FormData()
    fd.append('source', source)
    fd.append('dry_run', dryRun ? 'true' : 'false')
    for (const f of files) fd.append('files', f, f.name)
    return api.upload('/api/import/run', fd)
  },
}

export const recordsApi = {
  list: async (query = {}) => {
    await ready
    try {
      const res = await api.get('/api/records', query)
      setCache('records', res?.items || [])
      noteOnline()
      return recordQuery(query)
    } catch (e) {
      if (isTransient(e)) { noteOffline(); return recordQuery(query) }
      throw e
    }
  },
  stats: async () => {
    await ready
    try {
      const res = await api.get('/api/records/stats')
      noteOnline()
      return res
    } catch (e) {
      if (isTransient(e)) return recordsStats()
      throw e
    }
  },
  get: async (id) => {
    await ready
    try {
      const res = await api.get(`/api/records/${id}`)
      noteOnline()
      return res
    } catch (e) {
      if (isTransient(e)) {
        const local = findInView('record', id)
        if (local) return local
      }
      throw e
    }
  },
  create: (body) => offlineWrite('record', 'create', null, body),
  update: (id, body) => offlineWrite('record', 'update', id, body),
  remove: (id) => offlineWrite('record', 'delete', id),
}

export const favoritesApi = {
  list: async (query = {}) => {
    await ready
    try {
      const [f, t] = await Promise.all([
        api.get('/api/favorites', query),
        api.get('/api/favorite-tags'),
      ])
      setCache('favorites', f?.items || [])
      setCache('tags', t || [])
      noteOnline()
      return favoriteQuery(query)
    } catch (e) {
      if (isTransient(e)) { noteOffline(); return favoriteQuery(query) }
      throw e
    }
  },
  get: async (id) => {
    await ready
    try {
      const res = await api.get(`/api/favorites/${id}`)
      noteOnline()
      return res
    } catch (e) {
      if (isTransient(e)) {
        const local = findInView('favorite', id)
        if (local) return local
      }
      throw e
    }
  },
  create: (body) => offlineWrite('favorite', 'create', null, body),
  update: (id, body) => offlineWrite('favorite', 'update', id, body),
  remove: (id) => offlineWrite('favorite', 'delete', id),
  tags: async () => {
    await ready
    try {
      const t = await api.get('/api/favorite-tags')
      setCache('tags', t || [])
      noteOnline()
      return view().tags
    } catch (e) {
      if (isTransient(e)) { noteOffline(); return view().tags }
      throw e
    }
  },
  addTag: (name) => offlineWrite('tag', 'create', null, { name }),
  renameTag: (id, name) => offlineWrite('tag', 'update', id, { name }),
  removeTag: (id) => offlineWrite('tag', 'delete', id),
}

export const todosApi = {
  list: async (query = {}) => {
    await ready
    try {
      const res = await api.get('/api/todos', query)
      setCache('todos', res?.items || [])
      noteOnline()
      return todoQuery(query)
    } catch (e) {
      if (isTransient(e)) { noteOffline(); return todoQuery(query) }
      throw e
    }
  },
  get: async (id) => {
    await ready
    try {
      const res = await api.get(`/api/todos/${id}`)
      noteOnline()
      return res
    } catch (e) {
      if (isTransient(e)) {
        const local = findInView('todo', id)
        if (local) return local
      }
      throw e
    }
  },
  create: (body) => offlineWrite('todo', 'create', null, body),
  update: (id, body) => offlineWrite('todo', 'update', id, body),
  remove: (id) => offlineWrite('todo', 'delete', id),
}

export const filesApi = {
  list: (query) => api.get('/api/files', query),
  upload: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return api.upload('/api/files', fd)
  },
  remove: (id) => api.delete(`/api/files/${id}`),
  rename: (id, name) => api.patch(`/api/files/${id}`, { name }),
  downloadUrl: (id) => `/api/files/${id}/download`,
}

export const ledgerApi = {
  dims: () => api.get('/api/ledger-dimensions'),
  addDim: (name) => api.post('/api/ledger-dimensions', { name }),
  renameDim: (id, name) => api.patch(`/api/ledger-dimensions/${id}`, { name }),
  removeDim: (id) => api.delete(`/api/ledger-dimensions/${id}`),
  values: (dimension_id) => api.get('/api/ledger-dimension-values', { dimension_id }),
  addValue: (body) => api.post('/api/ledger-dimension-values', body),
  updateValue: (id, body) => api.patch(`/api/ledger-dimension-values/${id}`, body),
  removeValue: (id) => api.delete(`/api/ledger-dimension-values/${id}`),
  entries: (query) => api.get('/api/ledger-entries', query),
  addEntry: (body) => api.post('/api/ledger-entries', body),
  updateEntry: (id, body) => api.patch(`/api/ledger-entries/${id}`, body),
  removeEntry: (id) => api.delete(`/api/ledger-entries/${id}`),
  balance: (dimension_id) => api.get('/api/ledger/balance', { dimension_id }),
  stats: (query) => api.get('/api/ledger/stats', query),
}

export const sessionsApi = {
  list: () => api.get('/api/sessions'),
  create: (body = {}) => api.post('/api/sessions', body),
  rename: (id, name) => api.patch(`/api/sessions/${id}`, { name }),
  messages: (id, query) => api.get(`/api/sessions/${id}/messages`, query),
  chat: (id, body) => api.post(`/api/sessions/${id}/chat`, body),
  voice: (id, file) => {
    const fd = new FormData()
    fd.append('audio', file)
    return api.upload(`/api/sessions/${id}/voice`, fd)
  },
}

export const settingsApi = {
  segments: () => api.get('/api/prompt-segments'),
  addSegment: (body) => api.post('/api/prompt-segments', body),
  updateSegment: (id, body) => api.patch(`/api/prompt-segments/${id}`, body),
  preview: (sessionId) => api.get('/api/prompt-preview', { session_id: sessionId }),
  agentConfig: () => api.get('/api/agent-config'),
  updateAgentConfig: (body) => api.patch('/api/agent-config', body),
  // 工具条目
  tools: (sessionId) => api.get('/api/agent-tools', { session_id: sessionId }),
  addTool: (body) => api.post('/api/agent-tools', body),
  updateTool: (id, body) => api.patch(`/api/agent-tools/${id}`, body),
  removeTool: (id) => api.delete(`/api/agent-tools/${id}`),
  // 会话角色提示词
  updateRolePrompt: (sid, rolePrompt) => api.patch(`/api/sessions/${sid}/role-prompt`, { role_prompt: rolePrompt }),
  health: () => api.get('/health'),
}

// ---- 记忆对接（V2）：状态 + 手动投喂 ----
export const memoryApi = {
  status: () => api.get('/api/memory/status'),
  llmConfig: () => api.get('/api/memory/llm-config'),
  updateLlmConfig: (body) => api.patch('/api/memory/llm-config', body),
  // 记忆系统提示词（dig / judge / followup）：前端可配置
  prompts: () => api.get('/api/memory/prompts'),
  savePrompt: (key, content) => api.put(`/api/memory/prompts/${key}`, { content }),
  resetPrompt: (key) => api.post(`/api/memory/prompts/${key}/reset`),
  ingest: (body) => api.post('/api/memory/ingest', body),
  ingestStatus: () => api.get('/api/memory/ingest/status'),
  ingestRun: (full = false) => api.post('/api/memory/ingest/run', { full }),
  query: (body) => api.post('/api/memory/query', body),
  // 可视化：条目盘点 / 手动挖掘 / 条目软标记动作
  entries: (body) => api.post('/api/memory/entries', body || {}),
  dig: (body) => api.post('/api/memory/dig', body || {}),
  actEntry: (body) => api.post('/api/memory/act', body),
  // 待审 / 待合并等队列（待合并可点并/不并）
  pending: (queue = 'question') => api.get('/api/memory/pending', { queue }),
  // 被动注入（阶段3）：查看每轮注入的记忆快照 + 手动重攒
  injection: () => api.get('/api/memory/injection'),
  injectionRebuild: (query = '') => api.post('/api/memory/injection/rebuild', { query }),
  // 追问机制（阶段5，D63/D92）：扫队列建任务、AI 判断发出、状态落盘
  followup: () => api.get('/api/memory/followup'),
  followupScan: (force = false) => api.post('/api/memory/followup/scan', { force }),
  followupAnswer: (taskId) => api.post('/api/memory/followup/answer', { task_id: taskId }),
}

// ---- 备份归档（V2 阶段6，D30/D45/D46）：手动触发 + 本地快照 + 读回/恢复 ----
export const backupApi = {
  status: () => api.get('/api/backup/status'),
  run: () => api.post('/api/backup/run'),
  list: () => api.get('/api/backup/list'),
  detail: (id) => api.get(`/api/backup/${id}`),
  downloadUrl: (id) => `/api/backup/${id}/download`,
  remove: (id) => api.delete(`/api/backup/${id}`),
  restore: (id) => api.post(`/api/backup/${id}/restore`, { confirm: true }),
}

// ---- 访问密码（仅机主访问）：PIN 登录 + 状态 ----
export const authApi = {
  status: () => api.get('/api/auth/status'),
  login: (pin) => api.post('/api/auth/login', { pin }),
  logout: () => api.post('/api/auth/logout'),
}

initOffline({ api, toast: pushToast })
