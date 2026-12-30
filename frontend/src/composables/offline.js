/**
 * 离线兜底（日记 / 收藏 / 代办）：本地镜像 + 待同步队列 + 自动重放
 *
 * 设计原则：
 * - 任何写入先落本机 IndexedDB，再尝试同步；网络不好时绝不报错丢数据
 * - 队列按序重放，服务端生成的 id / 标签 id 自动回填并重映射后续操作
 * - 图片离线时以 dataURL 暂存，联网后自动补传到服务器再换成正式 URL
 * - 读取优先本地合并视图（服务端镜像 + 未同步改动），断网也能看能搜
 */
import { reactive } from 'vue'
import { fuzzyMatch, charCount } from './fuzzy'

const DB_NAME = 'scrollwork_offline_v1'
const DB_VERSION = 2
const STORE = 'kv'
const BLOB_STORE = 'blobs'
const STATE_KEY = 'state'

export const status = reactive({
  online: typeof navigator === 'undefined' ? true : navigator.onLine,
  pending: 0,
  syncing: false,
  offlineMode: false,
  lastError: '',
  lastSyncAt: 0,
})

const state = {
  records: [],     // 服务端日记镜像（不含未同步改动）
  favorites: [],   // 服务端收藏镜像
  tags: [],        // 服务端标签镜像
  todos: [],       // 服务端代办镜像
  queue: [],       // 待同步操作
  idMap: {},       // 临时 id -> 服务端 id
  urlMap: {},      // 离线图片引用 -> 服务端图片 URL
  previewMap: {},  // 离线图片引用 -> 本地 objectURL（仅当前会话预览）
  updatedAt: 0,
}

let http = null
let syncPromise = null
let syncTimer = null
let persistPromise = Promise.resolve()
let initialized = false
let toastFn = null
let bootListeners = false

export function initOffline({ api, toast }) {
  http = api
  toastFn = toast
  if (!bootListeners) {
    bootListeners = true
    window.addEventListener('online', onOnline)
    window.addEventListener('offline', onOffline)
    document.addEventListener('visibilitychange', onVisible)
    setInterval(() => {
      if (status.online && state.queue.length && !status.syncing) sync({ quiet: true })
    }, 15000)
    ready.then(() => {
      if (status.online && state.queue.length) sync({ quiet: true })
    })
  }
}

export function setOfflineToast(fn) { toastFn = fn }

function notify(msg, type = 'info', timeout = 4200) {
  if (toastFn) toastFn(msg, type, timeout)
}

function onOnline() {
  status.online = true
  if (state.queue.length) sync()
}
function onOffline() {
  status.online = false
  if (state.queue.length) notify(`网络已断开，${state.queue.length} 条改动已存本机，联网后自动同步`, 'info', 5000)
}
function onVisible() {
  if (document.visibilityState === 'visible' && status.online && state.queue.length) sync({ quiet: true })
}

// HTTP_400 是反代/传输层空响应（Apache 400），不是后端业务 400（业务错误 code=BAD_REQUEST）
export const isTransient = (err) =>
  !err || err.code === 'NETWORK_ERROR' || err.code === 'HTTP_400' || err.status === 0 || [502, 503, 504].includes(err.status)

function openDb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION)
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains(STORE)) req.result.createObjectStore(STORE)
      if (!req.result.objectStoreNames.contains(BLOB_STORE)) req.result.createObjectStore(BLOB_STORE)
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

async function loadState() {
  try {
    const db = await openDb()
    const data = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readonly')
      const req = tx.objectStore(STORE).get(STATE_KEY)
      req.onsuccess = () => resolve(req.result)
      req.onerror = () => reject(req.error)
    })
    db.close()
    if (data && typeof data === 'object') {
      state.records = Array.isArray(data.records) ? data.records : []
      state.favorites = Array.isArray(data.favorites) ? data.favorites : []
      state.tags = Array.isArray(data.tags) ? data.tags : []
      state.todos = Array.isArray(data.todos) ? data.todos : []
      state.queue = Array.isArray(data.queue) ? data.queue : []
      state.idMap = data.idMap && typeof data.idMap === 'object' ? data.idMap : {}
      state.urlMap = data.urlMap && typeof data.urlMap === 'object' ? data.urlMap : {}
      state.previewMap = {}
      state.updatedAt = data.updatedAt || 0
    }
  } catch {
    // IndexedDB 不可用（隐私模式等）：退化为内存态，仍不丢当前会话数据
  }
  status.pending = state.queue.length
  status.offlineMode = state.queue.length > 0
  initialized = true
  rebuildPreviews()
}

export const ready = loadState()

function persist() {
  status.pending = state.queue.length
  status.offlineMode = state.queue.length > 0
  state.updatedAt = Date.now()
  const snapshot = {
    records: state.records,
    favorites: state.favorites,
    tags: state.tags,
    todos: state.todos,
    queue: state.queue,
    idMap: state.idMap,
    urlMap: state.urlMap,
    updatedAt: state.updatedAt,
  }
  persistPromise = persistPromise.then(async () => {
    try {
      const db = await openDb()
      await new Promise((resolve, reject) => {
        const tx = db.transaction(STORE, 'readwrite')
        tx.objectStore(STORE).put(snapshot, STATE_KEY)
        tx.oncomplete = () => resolve()
        tx.onerror = () => reject(tx.error)
      })
      db.close()
    } catch {
      status.lastError = '本机存储写入失败，请检查浏览器存储空间'
      notify('本机存储写入失败，请检查浏览器存储空间', 'error', 6000)
    }
  })
  return persistPromise
}

export function flushPersist() { return persist() }

const rid = (prefix) => `tmp_${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
const nowIso = () => new Date().toISOString()
export const resolveId = (id) => (id && state.idMap[id]) || id
const replaceUrl = (s) => {
  if (typeof s !== 'string') return s
  let out = s
  const maps = { ...state.previewMap, ...state.urlMap }
  for (const [from, to] of Object.entries(maps)) {
    if (out.includes(from)) out = out.split(from).join(to)
  }
  return out
}
function rewriteUrls(obj) {
  if (typeof obj === 'string') return replaceUrl(obj)
  if (Array.isArray(obj)) return obj.map(rewriteUrls)
  if (obj && typeof obj === 'object') {
    const out = {}
    for (const [k, v] of Object.entries(obj)) out[k] = rewriteUrls(v)
    return out
  }
  return obj
}

// ---- 把未同步操作叠加到服务端镜像上，得到用户当前应看到的视图 ----
function applyRecords(base, queue) {
  const items = base.map((r) => ({ ...r }))
  for (const op of queue) {
    if (op.kind !== 'record') continue
    const id = resolveId(op.targetId || op.localId)
    if (op.op === 'create') {
      const i = items.findIndex((x) => x.id === id)
      const rec = { id, content: '', day: '', title: null, created_at: op.createdAt, updated_at: op.createdAt, ...op.body }
      if (i >= 0) items[i] = { ...items[i], ...rec }
      else items.push(rec)
    } else if (op.op === 'update') {
      const i = items.findIndex((x) => x.id === id)
      if (i >= 0) items[i] = { ...items[i], ...op.body, updated_at: op.createdAt }
    } else if (op.op === 'delete') {
      const i = items.findIndex((x) => x.id === id)
      if (i >= 0) items.splice(i, 1)
    }
  }
  return items
}

function applyTags(base, queue) {
  const items = base.map((t) => ({ ...t }))
  for (const op of queue) {
    if (op.kind !== 'tag') continue
    const id = resolveId(op.targetId || op.localId)
    if (op.op === 'create') {
      if (!items.some((x) => x.id === id)) items.push({ id, ...op.body })
    } else if (op.op === 'update') {
      const i = items.findIndex((x) => x.id === id)
      if (i >= 0) items[i] = { ...items[i], ...op.body }
    } else if (op.op === 'delete') {
      const i = items.findIndex((x) => x.id === id)
      if (i >= 0) items.splice(i, 1)
    }
  }
  return items
}

function applyFavorites(base, queue, tags) {
  const items = base.map((f) => ({ ...f, images: [...(f.images || [])], tag_ids: [...(f.tag_ids || [])], tags: [...(f.tags || [])] }))
  const byId = (arr, id) => arr.find((x) => x.id === id)
  for (const op of queue) {
    if (op.kind !== 'favorite') continue
    const id = resolveId(op.targetId || op.localId)
    if (op.op === 'create') {
      const body = rewriteUrls(op.body || {})
      const tagIds = (body.tag_ids || []).map(resolveId)
      const rec = {
        id, kind: body.kind || 'text', content: '', images: [], title: null,
        created_at: op.createdAt, ...body, tag_ids: tagIds,
        tags: tagIds.map((tid) => byId(tags, tid)).filter(Boolean),
      }
      const i = items.findIndex((x) => x.id === id)
      if (i >= 0) items[i] = { ...items[i], ...rec }
      else items.push(rec)
    } else if (op.op === 'update') {
      const i = items.findIndex((x) => x.id === id)
      if (i < 0) continue
      const body = rewriteUrls(op.body || {})
      const next = { ...items[i], ...body, updated_at: op.createdAt }
      if (body.tag_ids) {
        next.tag_ids = body.tag_ids.map(resolveId)
        next.tags = next.tag_ids.map((tid) => byId(tags, tid)).filter(Boolean)
      }
      items[i] = next
    } else if (op.op === 'delete') {
      const i = items.findIndex((x) => x.id === id)
      if (i >= 0) items.splice(i, 1)
    }
  }
  return items
}

function applyTodos(base, queue) {
  const items = base.map((t) => ({ ...t }))
  for (const op of queue) {
    if (op.kind !== 'todo') continue
    const id = resolveId(op.targetId || op.localId)
    if (op.op === 'create') {
      const rec = {
        id, title: '', note: null, due_day: null, priority: 'medium',
        category: null, done: false, created_day: '', created_at: op.createdAt,
        updated_at: op.createdAt, completed_at: null, ...op.body,
      }
      const i = items.findIndex((x) => x.id === id)
      if (i >= 0) items[i] = { ...items[i], ...rec }
      else items.push(rec)
    } else if (op.op === 'update') {
      const i = items.findIndex((x) => x.id === id)
      if (i >= 0) items[i] = { ...items[i], ...op.body, updated_at: op.createdAt }
    } else if (op.op === 'delete') {
      const i = items.findIndex((x) => x.id === id)
      if (i >= 0) items.splice(i, 1)
    }
  }
  return items
}

export function view() {
  const tags = applyTags(state.tags, state.queue)
  const records = applyRecords(state.records, state.queue)
  const favorites = applyFavorites(state.favorites, state.queue, tags)
  const todos = applyTodos(state.todos, state.queue)
  return { records, favorites, tags, todos }
}

const ARCHIVE = '归档'
export function recordQuery(params = {}) {
  let items = view().records
  if (params.day) items = items.filter((r) => r.day === params.day)
  if (params.day_from) items = items.filter((r) => r.day >= params.day_from)
  if (params.day_to) items = items.filter((r) => r.day <= params.day_to)
  const kw = String(params.q || '').trim()
  if (kw) items = items.filter((r) => fuzzyMatch(r.content, kw))
  items.sort((a, b) => String(b.day).localeCompare(String(a.day)) || String(b.created_at).localeCompare(String(a.created_at)))
  const offset = Number(params.offset || 0)
  const limit = params.limit == null ? items.length : Number(params.limit)
  return { items: items.slice(offset, offset + limit), total: items.length, limit, offset }
}

export function favoriteQuery(params = {}) {
  const { favorites, tags } = view()
  const archive = tags.find((t) => t.name === ARCHIVE)
  let items = favorites
  if (params.kind) items = items.filter((f) => f.kind === params.kind)
  if (params.archived === true || params.archived === 'true') {
    items = items.filter((f) => archive && (f.tag_ids || []).includes(archive.id))
  } else if (params.archived === false || params.archived === 'false') {
    items = items.filter((f) => !archive || !(f.tag_ids || []).includes(archive.id))
  }
  if (params.tag_id) {
    const tid = resolveId(params.tag_id)
    items = items.filter((f) => (f.tag_ids || []).includes(tid))
  }
  const kw = String(params.q || '').trim()
  if (kw) {
    items = items.filter((f) => fuzzyMatch(
      f.kind === 'image' ? (f.title || '') : ((f.title || '') + '\n' + (f.content || '')), kw
    ))
  }
  items.sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))
  const offset = Number(params.offset || 0)
  const limit = params.limit == null ? items.length : Number(params.limit)
  return { items: items.slice(offset, offset + limit), total: items.length, limit, offset }
}

export function todoQuery(params = {}) {
  let items = view().todos
  const st = params.status || 'all'
  if (st === 'active') items = items.filter((t) => !t.done)
  else if (st === 'done') items = items.filter((t) => !!t.done)
  if (params.category) items = items.filter((t) => t.category === params.category)
  const kw = String(params.q || '').trim()
  if (kw) items = items.filter((t) => fuzzyMatch((t.title || '') + '\n' + (t.note || ''), kw))
  items.sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')))
  items.sort((a, b) => Number(!!a.done) - Number(!!b.done) || String(a.due_day || '9999-12-31').localeCompare(String(b.due_day || '9999-12-31')))
  const offset = Number(params.offset || 0)
  const limit = params.limit == null ? items.length : Number(params.limit)
  return { items: items.slice(offset, offset + limit), total: items.length, limit, offset }
}

export function recordsStats() {
  const items = view().records
  return { total: items.length, total_chars: items.reduce((n, r) => n + charCount(r.content), 0) }
}

const VIEW_KEY = {
  record: 'records', records: 'records',
  favorite: 'favorites', favorites: 'favorites',
  tag: 'tags', tags: 'tags',
  todo: 'todos', todos: 'todos',
}

export function setCache(kind, items) {
  if (!Array.isArray(items)) return
  if (VIEW_KEY[kind]) state[VIEW_KEY[kind]] = plain(items)
  persist()
}

export function findInView(kind, id) {
  const v = view()
  const key = VIEW_KEY[kind] || 'favorites'
  return v[key].find((x) => x.id === id || x.id === resolveId(id)) || null
}

// ---- 本地写入 + 入队 ----
// 视图传入的 body 可能是 Vue 响应式代理，IndexedDB 无法结构化克隆，先转成纯数据
const plain = (v) => (v == null ? v : JSON.parse(JSON.stringify(v)))

export function enqueueWrite(kind, op, targetId, body) {
  const data = plain(body) || {}
  const id = targetId || rid(kind === 'record' ? 'r' : kind === 'tag' ? 't' : kind === 'todo' ? 'td' : 'f')
  // 防重复提交：30 秒内同类型、同内容的未同步 create 合并为一条，
  // 避免弱网下连点保存生成多条一模一样的收藏
  if (op === 'create') {
    const sig = JSON.stringify(data)
    const now = Date.now()
    const dup = state.queue.find((q) =>
      q.kind === kind && q.op === 'create' &&
      JSON.stringify(q.body || {}) === sig &&
      now - Date.parse(q.createdAt || 0) < 30000
    )
    if (dup) return findInView(kind, dup.localId || dup.targetId)
  }
  const createIdx = op === 'create' ? -1 : state.queue.findIndex((q) => q.kind === kind && q.op === 'create' && (q.localId === id || q.targetId === id || resolveId(q.localId) === resolveId(id)))
  const entry = { kind, op, targetId: id, localId: op === 'create' ? id : null, body: data, createdAt: nowIso(), attempts: 0 }
  if (op === 'update' && createIdx >= 0) {
    // 尚未同步的新条目：直接合并进创建操作，不产生多余请求
    state.queue[createIdx].body = { ...(state.queue[createIdx].body || {}), ...data }
  } else if (op === 'delete' && createIdx >= 0) {
    // 尚未同步的新条目被删：直接撤掉创建操作及其后续操作
    const localId = state.queue[createIdx].localId
    state.queue = state.queue.filter((q, i) => i !== createIdx && q.targetId !== localId)
  } else {
    state.queue.push(entry)
  }
  persist()
  return findInView(kind, id)
}

// ---- 图片：离线原文件单独存 IndexedDB blobs，正文只放短引用 ----
// 避免把多张大图转成 dataURL 塞进收藏正文，撑爆队列与同步请求体
const isPendingImage = (v) =>
  typeof v === 'string' && (v.startsWith('data:image/') || v.startsWith('offline://blob_'))

function hasPendingImage(v) {
  if (isPendingImage(v)) return true
  if (Array.isArray(v)) return v.some(hasPendingImage)
  if (v && typeof v === 'object') return Object.values(v).some(hasPendingImage)
  return false
}

// 视图显示离线图片时把内部引用换成可预览的本地地址
export const previewUrl = (u) => {
  if (typeof u !== 'string' || !u.startsWith('offline://blob_')) return u
  return state.urlMap[u] || state.previewMap[u] || u
}

export async function offlineImageRef(file) {
  const ref = `offline://blob_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
  const db = await openDb()
  try {
    await new Promise((resolve, reject) => {
      const tx = db.transaction(BLOB_STORE, 'readwrite')
      tx.objectStore(BLOB_STORE).put({ file, name: file?.name || 'photo.jpg' }, ref)
      tx.oncomplete = () => resolve()
      tx.onerror = () => reject(tx.error)
    })
  } finally { db.close() }
  if (typeof URL !== 'undefined' && URL.createObjectURL) state.previewMap[ref] = URL.createObjectURL(file)
  return ref
}

async function getOfflineBlob(ref) {
  const db = await openDb()
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(BLOB_STORE, 'readonly')
      const req = tx.objectStore(BLOB_STORE).get(ref)
      req.onsuccess = () => resolve(req.result)
      req.onerror = () => reject(req.error)
    })
  } finally { db.close() }
}

async function deleteOfflineBlob(ref) {
  const db = await openDb()
  try {
    await new Promise((resolve, reject) => {
      const tx = db.transaction(BLOB_STORE, 'readwrite')
      tx.objectStore(BLOB_STORE).delete(ref)
      tx.oncomplete = () => resolve()
      tx.onerror = () => reject(tx.error)
    })
  } finally { db.close() }
}

// 刷新后重建离线图片的本机预览（同步成功后会被正式 URL 替换）
async function rebuildPreviews() {
  const refs = new Set()
  const collect = (v) => {
    if (typeof v === 'string' && v.startsWith('offline://blob_')) refs.add(v)
    else if (Array.isArray(v)) v.forEach(collect)
    else if (v && typeof v === 'object') Object.values(v).forEach(collect)
  }
  collect(state.queue.map((q) => q.body))
  collect(state.records)
  collect(state.favorites)
  for (const ref of refs) {
    if (state.urlMap[ref] || state.previewMap[ref]) continue
    try {
      const found = await getOfflineBlob(ref)
      if (found?.file && URL.createObjectURL) state.previewMap[ref] = URL.createObjectURL(found.file)
    } catch { /* 忽略损坏的离线图片 */ }
  }
}

function dataUrlToFile(dataUrl) {
  const [head, b64] = String(dataUrl).split(',')
  const mime = (head.match(/data:([^;]+)/) || [])[1] || 'image/jpeg'
  const bin = atob(b64 || '')
  const bytes = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
  return new File([bytes], 'offline-upload.' + (mime.split('/')[1] || 'jpg'), { type: mime })
}

function safeUploadName(file) {
  const ext = (String(file?.name || '').split('.').pop() || '').toLowerCase()
  const ok = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'avif', 'heic', 'heif'].includes(ext)
  return `img_${Date.now().toString(36)}.${ok ? ext : 'jpg'}`
}

async function uploadPendingImage(file) {
  let lastErr
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const fd = new FormData()
      fd.append('image', file, safeUploadName(file))
      const res = await http.upload('/api/uploads/images', fd)
      if (res?.url) return res.url
      lastErr = new Error('图片上传未返回地址')
    } catch (e) {
      lastErr = e
    }
    if (attempt < 2) await new Promise((r) => setTimeout(r, 400 * (attempt + 1)))
  }
  throw lastErr
}

async function materializeBody(body) {
  if (!body || !hasPendingImage(body)) return body
  const out = plain(body)
  const refs = new Set()
  const collect = (v) => {
    if (isPendingImage(v)) refs.add(v)
    else if (Array.isArray(v)) v.forEach(collect)
    else if (v && typeof v === 'object') Object.values(v).forEach(collect)
  }
  collect(out)
  for (const ref of refs) {
    if (state.urlMap[ref]) continue
    let file
    if (ref.startsWith('offline://blob_')) {
      const found = await getOfflineBlob(ref)
      file = found?.file
    } else {
      file = dataUrlToFile(ref)
    }
    if (!file) throw new Error('离线图片数据缺失，请重新添加该图片')
    const url = await uploadPendingImage(file)
    state.urlMap[ref] = url
    // 同步替换所有队列和镜像里的离线图片地址
    for (const q of state.queue) q.body = rewriteUrls(q.body)
    state.records = rewriteUrls(state.records)
    state.favorites = rewriteUrls(state.favorites)
    persist()
    if (ref.startsWith('offline://blob_')) {
      if (state.previewMap[ref]) {
        URL.revokeObjectURL?.(state.previewMap[ref])
        delete state.previewMap[ref]
      }
      await deleteOfflineBlob(ref)
    }
  }
  return rewriteUrls(out)
}

// ---- 队列重放 ----
async function replay(op) {
  const targetId = resolveId(op.targetId || op.localId)
  const body = await materializeBody(op.body || {})
  if (op.kind === 'tag') {
    if (op.op === 'create') {
      let res
      try {
        res = await http.post('/api/favorite-tags', body)
      } catch (e) {
        if (e.status === 409) {
          const all = await http.get('/api/favorite-tags')
          const found = (all || []).find((t) => t.name === body.name)
          if (found) { state.idMap[op.localId] = found.id; return }
        }
        throw e
      }
      state.idMap[op.localId] = res.id
      return
    }
    if (op.op === 'update') return http.patch(`/api/favorite-tags/${targetId}`, body)
    if (op.op === 'delete') return http.delete(`/api/favorite-tags/${targetId}`)
  }
  if (op.kind === 'record') {
    if (op.op === 'create') {
      const res = await http.post('/api/records', body)
      state.idMap[op.localId] = res.id
      return
    }
    if (op.op === 'update') return http.patch(`/api/records/${targetId}`, body)
    if (op.op === 'delete') return http.delete(`/api/records/${targetId}`)
  }
  if (op.kind === 'favorite') {
    const b = { ...body }
    if (b.tag_ids) b.tag_ids = b.tag_ids.map(resolveId)
    if (op.op === 'create') {
      const res = await http.post('/api/favorites', b)
      state.idMap[op.localId] = res.id
      return
    }
    if (op.op === 'update') return http.patch(`/api/favorites/${targetId}`, b)
    if (op.op === 'delete') return http.delete(`/api/favorites/${targetId}`)
  }
  if (op.kind === 'todo') {
    if (op.op === 'create') {
      const res = await http.post('/api/todos', body)
      state.idMap[op.localId] = res.id
      return
    }
    if (op.op === 'update') return http.patch(`/api/todos/${targetId}`, body)
    if (op.op === 'delete') return http.delete(`/api/todos/${targetId}`)
  }
}

async function refreshFromServer() {
  const [records, favorites, tags, todos] = await Promise.all([
    http.get('/api/records', { limit: 5000 }),
    http.get('/api/favorites', { limit: 5000 }),
    http.get('/api/favorite-tags'),
    http.get('/api/todos', { limit: 5000 }),
  ])
  state.records = records?.items || []
  state.favorites = favorites?.items || []
  state.tags = tags || []
  state.todos = todos?.items || []
  persist()
}

export function sync({ quiet = false } = {}) {
  if (!initialized) return ready.then(() => sync({ quiet }))
  if (syncPromise) return syncPromise
  if (!state.queue.length) return Promise.resolve(0)
  status.syncing = true
  status.lastError = ''
  syncPromise = (async () => {
    let done = 0
    while (state.queue.length) {
      const op = state.queue[0]
      op.attempts = (op.attempts || 0) + 1
      try {
        await replay(op)
        state.queue.shift()
        done++
        persist()
      } catch (e) {
        if (e.status === 404) {
          // 服务端已不存在（可能已删除），视为同步完成，避免队列卡死
          state.queue.shift()
          done++
          persist()
          continue
        }
        if (isTransient(e)) {
          status.lastError = '网络不佳，改动仍安全保存在本机'
          break
        }
        status.lastError = e?.message || '同步失败，改动已保留在本机'
        if (!quiet) notify('部分改动同步失败，已保留在本机：' + status.lastError, 'error', 6000)
        break
      }
    }
    if (done && !state.queue.length) {
      try { await refreshFromServer() } catch { /* 刷新失败不影响队列结果 */ }
      status.lastSyncAt = Date.now()
      status.lastError = ''
      status.offlineMode = false
      if (!quiet) notify(`已同步 ${done} 条离线改动`, 'success')
    }
    persist()
    return done
  })().finally(() => {
    syncPromise = null
    status.syncing = false
  })
  return syncPromise
}

export function triggerSync({ quiet = false } = {}) {
  // 浏览器在线状态可能滞后/误报，点「立即同步」时总是实际尝试一次
  if (!status.online && !quiet) notify('正在尝试同步本机改动…', 'info')
  return sync({ quiet })
}

export async function clearOfflineState() {
  state.records = []; state.favorites = []; state.tags = []; state.todos = []
  state.queue = []; state.idMap = {}; state.urlMap = {}
  for (const u of Object.values(state.previewMap)) URL.revokeObjectURL?.(u)
  state.previewMap = {}
  const db = await openDb()
  try {
    await new Promise((resolve, reject) => {
      const tx = db.transaction(BLOB_STORE, 'readwrite')
      tx.objectStore(BLOB_STORE).clear()
      tx.oncomplete = () => resolve()
      tx.onerror = () => reject(tx.error)
    })
  } finally { db.close() }
  persist()
}

if (typeof window !== 'undefined' && import.meta.env.DEV) {
  window.__swOffline = { state, status }
}
