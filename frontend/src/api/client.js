/**
 * 统一请求层（D117 硬约束）：全应用只走这里，禁止组件里散落 fetch/axios。
 * - 相对路径 /api，开发期由 vite 代理，生产同域部署
 * - 统一错误体 {code,message,detail} → 抛 ApiError
 * - 仅 JSON 与 multipart 两种，不混用
 */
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

async function request(method, path, { body, query, form, headers } = {}) {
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

  let resp
  try {
    resp = await fetch(url.pathname + url.search, opts)
  } catch (e) {
    throw new ApiError('NETWORK_ERROR', '无法连接后端服务，请确认已启动。', null, 0)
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

// 图片上传到静态资源（对话/日记/收藏/头像共用）
export const imagesApi = {
  upload: (file) => {
    const fd = new FormData()
    fd.append('image', file)
    return api.upload('/api/uploads/images', fd).then((r) => r.url)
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
  list: (query) => api.get('/api/records', query),
  stats: () => api.get('/api/records/stats'),
  get: (id) => api.get(`/api/records/${id}`),
  create: (body) => api.post('/api/records', body),
  update: (id, body) => api.patch(`/api/records/${id}`, body),
  remove: (id) => api.delete(`/api/records/${id}`),
}

export const favoritesApi = {
  list: (query) => api.get('/api/favorites', query),
  get: (id) => api.get(`/api/favorites/${id}`),
  create: (body) => api.post('/api/favorites', body),
  update: (id, body) => api.patch(`/api/favorites/${id}`, body),
  remove: (id) => api.delete(`/api/favorites/${id}`),
  tags: () => api.get('/api/favorite-tags'),
  addTag: (name) => api.post('/api/favorite-tags', { name }),
  renameTag: (id, name) => api.patch(`/api/favorite-tags/${id}`, { name }),
  removeTag: (id) => api.delete(`/api/favorite-tags/${id}`),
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
