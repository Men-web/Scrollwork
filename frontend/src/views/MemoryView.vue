<script setup>
import { ref, computed, onMounted } from 'vue'
import Icon from '../components/Icon.vue'
import { memoryApi, sessionsApi, backupApi } from '../api/client'
import { pushToast, notifyError } from '../composables/toast'
import { confirmDialog } from '../composables/confirm'

// V2 记忆页：投喂状态 + 手动投喂 + 检索验证（阶段3召回的前端落点）
const ingestStatus = ref(null)
const memoryStatus = ref(null)
const ingestBusy = ref(false)

// 真实数据投喂（前端粘贴原文 → 八格 → memory__ingest）
const rawText = ref('')
const rawKind = ref('diary')
const rawSpeaker = ref('user')
const rawDay = ref(new Date().toISOString().slice(0, 10))
const rawUserId = ref('u_local')
const rawBusy = ref(false)
const rawResult = ref(null)
async function feedRaw() {
  if (rawBusy.value) return
  const lines = rawText.value.split(/\r?\n/).map(s => s.trim()).filter(Boolean)
  if (!lines.length) { pushToast('请先粘贴至少一条原文', 'error'); return }
  rawBusy.value = true
  try {
    const stamp = Date.now()
    const items = lines.map((text, i) => ({
      text, kind: rawKind.value, speaker: rawSpeaker.value, role_id: '',
      day: rawDay.value, locator: `manual:${rawDay.value}#${stamp}#${i + 1}`,
      revision: 1, updated_at: '',
    }))
    rawResult.value = await memoryApi.ingest({ user_id: rawUserId.value, items, compress_llm: true })
    const r = rawResult.value
    pushToast(r.status === 'dig_failed' ? `原料已落盘，但提炼失败：${r.error || '见结果'}`
      : `已投喂：接受 ${r.accepted || 0} / 重复 ${r.duplicates || 0} / 提炼 ${r.created || 0}`, r.status === 'ok' ? 'success' : 'error')
    rawText.value = ''
    await load()
  } catch (e) { notifyError(e) }
  finally { rawBusy.value = false }
}

const q = ref('')
const topK = ref(5)
const roleId = ref('')
const includeProvenance = ref(false)
const sessions = ref([])
const results = ref([])
const queryBusy = ref(false)
const queried = ref(false)

// 被动注入快照（阶段3）
const injection = ref(null)
const rebuildBusy = ref(false)
async function loadInjection() {
  try { injection.value = await memoryApi.injection() } catch (e) { notifyError(e) }
}
async function rebuildInjection() {
  if (rebuildBusy.value) return
  rebuildBusy.value = true
  try {
    const r = await memoryApi.injectionRebuild('')
    pushToast(`已重攒注入：${r.item_count} 条记忆`, 'success')
    await loadInjection()
  } catch (e) { notifyError(e) }
  finally { rebuildBusy.value = false }
}

// 追问机制（阶段5）
const followup = ref(null)
const followupBusy = ref(false)
async function loadFollowup() {
  try { followup.value = await memoryApi.followup() } catch (e) { notifyError(e) }
}
async function scanFollowup(force = false) {
  if (followupBusy.value) return
  followupBusy.value = true
  try {
    const r = await memoryApi.followupScan(force)
    const n = r.emit?.emitted?.length || 0
    pushToast(`追问扫描：新建 ${r.scan?.created || 0} 个任务，发出 ${n} 条原文追问`, 'success')
    await loadFollowup()
  } catch (e) { notifyError(e) }
  finally { followupBusy.value = false }
}
async function answerFollowup(t) {
  try {
    await memoryApi.followupAnswer(t.id)
    pushToast('已标记为已答', 'success')
    await loadFollowup()
  } catch (e) { notifyError(e) }
}
const FOLLOWUP_STATUS_LABEL = { pending: '待判断', asked: '已发出', answered: '已回答', expired: '已过期' }

// 备份归档（阶段6，D30/D45/D46）
const backupStatus = ref(null)
const backups = ref([])
const backupBusy = ref(false)
const backupDetail = ref(null)
const detailBusy = ref(false)
async function loadBackups() {
  try {
    const [st, lst] = await Promise.all([backupApi.status(), backupApi.list()])
    backupStatus.value = st
    backups.value = lst.items || []
  } catch (e) { notifyError(e) }
}
async function runBackup() {
  if (backupBusy.value) return
  backupBusy.value = true
  try {
    const r = await backupApi.run()
    pushToast(`备份完成：${r.total_rows} 行 / ${Object.keys(r.table_counts).length} 张表`, 'success')
    await loadBackups()
  } catch (e) { notifyError(e) }
  finally { backupBusy.value = false }
}
async function showBackupDetail(id) {
  detailBusy.value = true
  try { backupDetail.value = await backupApi.detail(id) } catch (e) { notifyError(e) }
  finally { detailBusy.value = false }
}
async function removeBackup(id) {
  try {
    await backupApi.remove(id)
    if (backupDetail.value?.id === id) backupDetail.value = null
    pushToast('已删除该备份', 'success')
    await loadBackups()
  } catch (e) { notifyError(e) }
}
async function restoreBackup(id) {
  const ok = await confirmDialog({
    title: '恢复快照',
    message: '恢复会用该快照覆盖当前全部数据（恢复前会自动留一份安全绳快照）。确定继续？',
    confirmText: '恢复',
    danger: true,
    icon: 'refresh',
  })
  if (!ok) return
  backupBusy.value = true
  try {
    const r = await backupApi.restore(id)
    pushToast(`已恢复：${r.total_rows} 行（安全绳 ${r.safety_backup}）`, 'success')
    backupDetail.value = null
    await loadBackups()
  } catch (e) { notifyError(e) }
  finally { backupBusy.value = false }
}
function fmtTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return isNaN(d.getTime()) ? iso : d.toLocaleString('zh-CN', { hour12: false })
}
function fmtSize(n) {
  if (!n) return '—'
  return n < 1024 ? `${n} B` : (n < 1024 * 1024 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`)
}

// 角色候选：后端 describe 返回的真实 role_id + 会话 id
const roleOptions = computed(() => {
  const roles = memoryStatus.value?.runtime?.roles || []
  const fromSessions = (sessions.value || []).map(s => ({ id: s.id, name: s.name || '未命名会话' }))
  const merged = [...roles.map(r => ({ id: r, name: r }))]
  for (const s of fromSessions) if (!merged.some(x => x.id === s.id)) merged.push(s)
  return merged
})

// 可视化：提炼条目 + 待审 + 待合并 + 手动挖掘 + 条目软标记
const entries = ref([])
const rawEntries = ref([])   // 投喂原文（原料）：单独展示，不受提炼面板筛选影响
const entryStatus = ref(null)
const entryFilter = ref({ kind: '', day_from: '', day_to: '', hideRaw: true })
const entryBusy = ref(false)
const digBusy = ref(false)
const lastAct = ref({})   // hash -> 最近动作（即时反馈，"假的没用"修复）
async function loadEntries() {
  if (entryBusy.value) return
  entryBusy.value = true
  try {
    const body = { limit: 200 }
    if (entryFilter.value.kind) body.kind = entryFilter.value.kind
    if (entryFilter.value.day_from) body.day_from = entryFilter.value.day_from
    if (entryFilter.value.day_to) body.day_to = entryFilter.value.day_to
    const r = await memoryApi.entries(body)
    let items = r.items || []
    if (entryFilter.value.hideRaw) items = items.filter(it => it.kind !== '原料' && it.kind !== 'raw')
    entries.value = items
    entryStatus.value = r.status || null
    if (r.error) pushToast(r.error, 'error')
    // 另取全量（不带筛选）里的原料，供「投喂原文」面板展示
    try {
      const all = await memoryApi.entries({ limit: 500, kind: '原料' })
      rawEntries.value = (all.items || []).filter(it => it.kind === '原料' || it.kind === 'raw')
    } catch (_) { /* 原文面板失败不影响主流程 */ }
  } catch (e) { notifyError(e) }
  finally { entryBusy.value = false }
}
async function runDig() {
  if (digBusy.value) return
  digBusy.value = true
  try {
    const r = await memoryApi.dig({})
    if (r.status === 'dig_failed') {
      pushToast(`挖掘失败：${r.error || '见结果'}`, 'error')
    } else {
      pushToast(`挖掘完成：新增 ${r.created || 0} 条`, 'success')
      await Promise.all([loadEntries(), loadPending()])
    }
  } catch (e) { notifyError(e) }
  finally { digBusy.value = false }
}
// 每条目三个硬动作：忘掉（移出视图）/ 归档（入档）/ 标志（加星）；恢复/取消归档按需显示
function entryActs(it) {
  const m = it.marks || []
  const acts = []
  if (m.includes('已忘') || m.includes('归档')) acts.push({ label: '恢复', action: '恢复' })
  else acts.push({ label: '忘掉', action: '忘掉' }, { label: '归档', action: '归档' })
  acts.push({ label: m.includes('标志') ? '取消标志' : '标志', action: m.includes('标志') ? '取消标志' : '标志' })
  return acts
}
async function runEntryAct(it, action) {
  try {
    const r = await memoryApi.actEntry({ action, key: it.hash })
    if (r.status === 'conflict') {
      pushToast(`版本冲突（期望 ${r.expected}，实际 ${r.actual}），请刷新`, 'error')
    } else if (r.status === 'error') {
      pushToast(r.error || '操作失败', 'error')
    } else {
      lastAct.value = { ...lastAct.value, [it.hash]: `${action} · v${r.version}` }
      pushToast(`已「${action}」${r.marks ? ' · 现在：' + r.marks.join('/') : ''}`, 'success')
      await loadEntries()
    }
  } catch (e) { notifyError(e) }
}

// 待审 / 待合并队列（数据本就存在，之前前端未展示）
const pending = ref({ queues: {} })
const pendingBusy = ref(false)
const pairBusy = ref({})
async function loadPending() {
  try {
    const r = await memoryApi.pending('merge')
    pending.value = r || { queues: {} }
  } catch (e) { notifyError(e) }
}
async function actPending(it, action, target) {
  const key = action === '不并' ? it.a : it.hash
  pairBusy.value[key] = true
  try {
    const r = await memoryApi.actEntry({ action, key, payload: target ? { target } : {} })
    if (r.status === 'ok') {
      pushToast(`已「${action}」`, 'success')
      await loadPending()
      lastAct.value = {}
      await loadEntries()
    } else pushToast(r.error || '操作失败', 'error')
  } catch (e) { notifyError(e) }
  finally { pairBusy.value[key] = false }
}

async function load() {
  try {
    const [ist, mst, sess] = await Promise.all([
      memoryApi.ingestStatus(), memoryApi.status(), sessionsApi.list(),
    ])
    ingestStatus.value = ist
    memoryStatus.value = mst
    sessions.value = sess || []
  } catch (e) { notifyError(e) }
  await Promise.all([loadInjection(), loadFollowup(), loadBackups(), loadEntries(), loadPending()])
}

async function runIngest(full = false) {
  if (ingestBusy.value) return
  ingestBusy.value = true
  try {
    const r = await memoryApi.ingestRun(full)
    pushToast(`投喂完成：对话 ${r.dialogue} 条、日记 ${r.diary} 条${r.status === 'noop' ? '（无新增）' : ''}`, 'success')
    await load()
  } catch (e) { notifyError(e) }
  finally { ingestBusy.value = false }
}

async function runQuery(text) {
  if (queryBusy.value) return
  if (text !== undefined) q.value = text
  if (!q.value.trim()) return
  queryBusy.value = true
  queried.value = true
  try {
    const body = { query: q.value.trim(), top_k: Number(topK.value) || 5 }
    if (roleId.value) body.role_id = roleId.value
    if (includeProvenance.value) body.include_provenance = true
    const r = await memoryApi.query(body)
    results.value = r.items || []
  } catch (e) { notifyError(e); results.value = [] }
  finally { queryBusy.value = false }
}

const KIND_LABEL = { dialogue_device: '对话·设备', dialogue_agent: '对话·助理', diary: '日记' }
function kindLabel(k) { return KIND_LABEL[k] || k || '—' }
function roleName(id) {
  if (!id) return '通用'
  const hit = roleOptions.value.find(x => x.id === id)
  return hit ? hit.name : id.slice(0, 8)
}
function scorePct(s) { return Math.round((Number(s) || 0) * 100) }
function scoreTone(s) { const p = scorePct(s); return p >= 60 ? 'high' : (p >= 30 ? 'mid' : 'low') }

onMounted(load)
</script>

<template>
  <div class="ax-page">
    <div class="page-head">
      <h1 class="ax-h1">记忆</h1>
      <p class="ax-sub">对话与日记投喂给记忆系统；检索验证记忆是否可被召回。真实记忆由 prism 提供，此处为对接与验证入口。</p>
    </div>

    <!-- 真实数据投喂：前端直接粘贴原文 -->
    <section class="panel" style="margin-bottom:16px">
      <h2>真实数据投喂</h2>
      <p class="ax-sub">一行一条原文，逐字粘贴；每行会作为一条八格原料投给 prism（按指纹去重，重复不会落第二份）。</p>
      <div class="field-row">
        <div class="field"><label>user_id</label><input v-model="rawUserId" /></div>
        <div class="field"><label>类型</label>
          <select v-model="rawKind">
            <option value="diary">日记</option>
            <option value="chat">聊天</option>
            <option value="followup">追问</option>
          </select>
        </div>
        <div class="field"><label>说话人</label>
          <select v-model="rawSpeaker">
            <option value="user">机主</option>
            <option value="assistant">助理</option>
            <option value="">空（日记）</option>
          </select>
        </div>
        <div class="field"><label>发生日</label><input v-model="rawDay" type="date" /></div>
      </div>
      <div class="field">
        <label>原文（每行一条）</label>
        <textarea v-model="rawText" rows="5" placeholder="例：我妈下周去医院复查膝盖，之前那个手术恢复得还行"></textarea>
      </div>
      <div class="toolbar" style="justify-content:flex-start;margin:0">
        <button type="button" class="ax-btn is-primary" :disabled="rawBusy || !rawText.trim()" @click="feedRaw">
          <Icon name="up" :size="15" /> {{ rawBusy ? '投喂中…' : '投喂到记忆内核' }}
        </button>
      </div>
      <div v-if="rawResult" class="mem-raw-result">
        <span class="ax-chip">状态 {{ rawResult.status || '—' }}</span>
        <span class="ax-label">接受 {{ rawResult.accepted || 0 }}</span>
        <span class="ax-label">重复 {{ rawResult.duplicates || 0 }}</span>
        <span class="ax-label">提炼 {{ rawResult.created || 0 }}</span>
        <span v-if="rawResult.error" class="ax-hint">错误：{{ rawResult.error }}</span>
      </div>
    </section>

    <div class="mem-grid">
      <!-- 投喂状态 + 手动触发 -->
      <section class="panel">
        <h2>投喂状态</h2>
        <div class="seg-row">
          <div class="label">当前 provider<small>真实 prism 内核（mcp）</small></div>
          <div class="val">{{ memoryStatus?.runtime?.provider || '—' }}</div>
        </div>
        <div class="seg-row">
          <div class="label">内存中条目<small>本次进程已投喂</small></div>
          <div class="val">{{ memoryStatus?.runtime?.items_in_memory ?? '—' }}</div>
        </div>
        <div class="seg-row">
          <div class="label">定时投喂<small>每日补投新增素材</small></div>
          <div class="val">{{ ingestStatus?.schedule?.enabled ? ('每日 ' + ingestStatus.schedule.hour + ':00') : '已关闭' }}</div>
        </div>
        <div class="seg-row">
          <div class="label">已投喂<small>对话 / 日记（上次数量）</small></div>
          <div class="val">{{ ingestStatus?.dialogue?.last_count || 0 }} / {{ ingestStatus?.diary?.last_count || 0 }}</div>
        </div>
        <div class="seg-row">
          <div class="label">压缩阈值<small>assistant 超长才截取，用户原文不动</small></div>
          <div class="val">{{ ingestStatus?.compress_chars || '—' }} 字</div>
        </div>
        <div class="toolbar" style="justify-content:flex-start;margin:12px 0 0;flex-wrap:wrap;gap:8px">
          <button type="button" class="ax-btn is-primary" :disabled="ingestBusy" @click="runIngest(false)">
            <Icon name="up" :size="15" /> {{ ingestBusy ? '投喂中…' : '投喂新增' }}
          </button>
          <button type="button" class="ax-btn" :disabled="ingestBusy" @click="runIngest(true)">全量重投</button>
        </div>
        <p class="ax-hint">手动触发与每日定时都只投新增，不会重复投喂历史；全量重投忽略游标。</p>
      </section>

      <!-- 被动注入快照（阶段3） -->
      <section class="panel">
        <h2>注入到提示词</h2>
        <p class="ax-sub">投喂后攒的检索快照，每轮对话固定注入到「记忆」段。</p>
        <div class="seg-row">
          <div class="label">注入开关<small>关掉则每轮不带记忆</small></div>
          <div class="val">{{ injection?.enabled ? '开启' : '关闭' }}</div>
        </div>
        <div class="seg-row">
          <div class="label">快照<small>条数 / 字数 / 攒取时间</small></div>
          <div class="val">{{ injection?.item_count || 0 }} 条 · {{ injection?.chars || 0 }} 字</div>
        </div>
        <div class="toolbar" style="justify-content:flex-start;margin:12px 0 0">
          <button type="button" class="ax-btn" :disabled="rebuildBusy" @click="rebuildInjection">
            <Icon name="up" :size="15" /> {{ rebuildBusy ? '重攒中…' : '重新攒记忆快照' }}
          </button>
        </div>
        <div v-if="injection?.text" class="mem-inject-text">{{ injection.text }}</div>
        <p v-else class="ax-hint">还没有注入快照。投喂一次或点「重新攒」生成。</p>
        <p class="ax-hint">在「设置 → 提示词拼接预览」里可看到这段被填进记忆段后的完整 system prompt。</p>
      </section>

      <!-- 检索验证 -->
      <section class="panel">
        <h2>检索验证</h2>
        <p class="ax-sub">搜自己的话验证投喂效果。</p>
        <div class="field">
          <label>关键词</label>
          <input v-model="q" placeholder="输入要检索的内容" @keyup.enter="runQuery()" />
        </div>
        <div class="mem-query-opts">
          <div class="field">
            <label>返回条数</label>
            <input v-model="topK" inputmode="numeric" placeholder="5" />
          </div>
          <div class="field">
            <label>角色（可选）</label>
            <select v-model="roleId">
              <option value="">全部</option>
              <option v-for="op in roleOptions" :key="op.id" :value="op.id">{{ op.name }}</option>
            </select>
          </div>
          <label class="mem-check"><input type="checkbox" v-model="includeProvenance" /> 显示出处</label>
        </div>
        <div class="toolbar" style="justify-content:flex-start;margin:12px 0 0">
          <button type="button" class="ax-btn is-primary" :disabled="queryBusy || !q.trim()" @click="runQuery()">
            <Icon name="search" :size="15" /> {{ queryBusy ? '检索中…' : '检索' }}
          </button>
        </div>

        <div v-if="queried" class="mem-results">
          <div v-if="results.length" v-for="(it, i) in results" :key="i" class="mem-hit">
            <div class="mem-hit-meta">
              <span class="ax-chip">{{ kindLabel(it.kind) }}</span>
              <span v-if="it.day" class="ax-label">{{ it.day }}</span>
              <span v-if="it.role_id" class="ax-label">角色：{{ roleName(it.role_id) }}</span>
              <span class="mem-score" :class="'tone-' + scoreTone(it.score)">
                相关度 {{ scorePct(it.score) }}%
                <span class="mem-score-bar"><i :style="{ width: scorePct(it.score) + '%' }"></i></span>
              </span>
            </div>
            <p class="mem-hit-text">{{ it.text }}</p>
            <div v-if="it.provenance" class="ax-hint">出处：{{ it.provenance.locator }} · rev {{ it.provenance.revision }}</div>
          </div>
          <p v-else class="ax-hint">没有命中——这个词与已有记忆不相关，或还没投喂过对应内容。</p>
        </div>
      </section>

      <!-- 提炼结果（独立大面板，第一眼可见） -->
      <section class="panel mem-entries-panel">
        <h2>提炼结果 · 记忆条目 <span class="mem-count">{{ entries.length }}</span></h2>
        <div class="mem-dig-stats" v-if="entryStatus">
          <span class="ax-chip">索引 {{ entryStatus.entries ?? 0 }}</span>
          <span class="ax-chip">已提炼 {{ entryStatus.digested ?? 0 }}</span>
          <span class="ax-chip">原料 {{ entryStatus.raw ?? 0 }}</span>
          <button type="button" class="ax-btn is-primary" :disabled="digBusy" @click="runDig">{{ digBusy ? '挖掘中…' : '手动挖掘' }}</button>
          <button type="button" class="ax-btn" :disabled="entryBusy" @click="loadEntries">{{ entryBusy ? '刷新中…' : '刷新' }}</button>
        </div>
        <div class="mem-entry-filters">
          <div class="field"><label>类型</label>
            <select v-model="entryFilter.kind" @change="loadEntries">
              <option value="">全部</option>
              <option value="观察">观察</option>
              <option value="事实">事实</option>
              <option value="思考">思考</option>
              <option value="原料">原料</option>
            </select>
          </div>
          <div class="field"><label>起始日</label><input v-model="entryFilter.day_from" type="date" @change="loadEntries" /></div>
          <div class="field"><label>结束日</label><input v-model="entryFilter.day_to" type="date" @change="loadEntries" /></div>
          <label class="mem-check"><input type="checkbox" v-model="entryFilter.hideRaw" @change="loadEntries" /> 只看提炼条目</label>
        </div>
        <div v-if="entries.length" class="mem-entries">
          <div v-for="it in entries" :key="it.hash" class="mem-entry">
            <div class="mem-entry-head">
              <span class="ax-chip">{{ kindLabel(it.kind) }}</span>
              <span v-if="it.day" class="ax-label">{{ it.day }}</span>
              <span v-for="m in it.marks" :key="m" class="ax-mark" :class="'mark-' + m">{{ m }}</span>
              <span v-if="lastAct[it.hash]" class="ax-label act-ok">✓ {{ lastAct[it.hash] }}</span>
            </div>
            <p class="mem-entry-text">{{ it.text }}</p>
            <div class="mem-entry-acts">
              <button v-for="a in entryActs(it)" :key="a.action" type="button" class="ax-btn mem-entry-act"
                      @click="runEntryAct(it, a.action)">{{ a.label }}</button>
            </div>
          </div>
        </div>
        <p v-else class="ax-hint">暂无提炼条目。先投喂原料，再点「手动挖掘」。</p>
      </section>

      <!-- 投喂原文（原料）：逐字原文，提炼的来源 -->
      <section class="panel mem-raw-panel">
        <h2>投喂原文 <span class="mem-count">{{ rawEntries.length }}</span></h2>
        <p class="ax-sub">逐字投喂的原文（八格原料），是上面提炼条目的来源。一行一条，按投喂顺序。</p>
        <div v-if="rawEntries.length" class="mem-raw-list">
          <div v-for="it in rawEntries" :key="it.hash" class="mem-raw-item">
            <span class="mem-raw-idx">{{ rawEntries.indexOf(it) + 1 }}</span>
            <div class="mem-raw-body">
              <p class="mem-raw-text">{{ it.text }}</p>
              <div class="mem-raw-meta">
                <span v-if="it.day" class="ax-label">{{ it.day }}</span>
                <span v-for="m in (it.marks || [])" :key="m" class="ax-mark" :class="'mark-' + m">{{ m }}</span>
                <span v-if="it.provenance?.source_file" class="ax-hint">来源 {{ it.provenance.source_file }}</span>
              </div>
            </div>
          </div>
        </div>
        <p v-else class="ax-hint">暂无投喂原文。在页面顶部「真实数据投喂」粘贴原文即可。</p>
      </section>

      <!-- 待审 + 待合并（数据本就存在，之前没展示） -->
      <section class="panel">
        <h2>待审 / 待合并</h2>
        <p class="ax-sub">待审＝程序闸门拦下待你放行；待合并＝TF-IDF 算出的可能重复对，你点并/不并。</p>
        <div class="mem-queue-head"><b>待审</b><span class="ax-chip">{{ (pending.queues?.['待审'] || []).length }}</span></div>
        <div v-if="(pending.queues?.['待审'] || []).length" class="mem-queue-list">
          <div v-for="it in pending.queues['待审']" :key="it.hash" class="mem-queue-item">
            <p class="mem-queue-text">{{ it.text }}</p>
            <div class="mem-entry-acts">
              <button type="button" class="ax-btn is-primary mem-entry-act" :disabled="pairBusy[it.hash]"
                      @click="actPending(it, '记忆')">记忆（放行）</button>
              <button type="button" class="ax-btn mem-entry-act" :disabled="pairBusy[it.hash]"
                      @click="actPending(it, '忘掉')">忘掉</button>
            </div>
          </div>
        </div>
        <p v-else class="ax-hint">没有待审条目。</p>
        <div class="mem-queue-head" style="margin-top:12px"><b>待合并</b><span class="ax-chip">{{ (pending.pairs || []).length }}</span></div>
        <div v-if="(pending.pairs || []).length" class="mem-queue-list">
          <div v-for="(p, i) in pending.pairs" :key="i" class="mem-pair-item">
            <div class="mem-pair-score">候选分 {{ p.候选分 }} · {{ p.judge || '—' }}</div>
            <p class="mem-queue-text"><b>A</b> {{ p.text_a }}</p>
            <p class="mem-queue-text"><b>B</b> {{ p.text_b }}</p>
            <div class="mem-entry-acts">
              <button type="button" class="ax-btn is-primary mem-entry-act" :disabled="pairBusy[p.a]"
                      @click="actPending(p, '并', p.b)">并</button>
              <button type="button" class="ax-btn mem-entry-act" :disabled="pairBusy[p.a]"
                      @click="actPending(p, '不并', p.b)">不并</button>
            </div>
          </div>
        </div>
        <p v-else class="ax-hint">没有待合并候选对。</p>
      </section>

      <!-- 追问：只提供带追问的原文 -->
      <section class="panel">
        <h2>追问 · 带追问的原文</h2>
        <p class="ax-sub">记忆只给「原文 + 追问点」，发出内容即原文，不生成话术。经 App 会话发出。</p>
        <div class="mem-fu-counts">
          <span class="ax-chip" v-for="(label, key) in FOLLOWUP_STATUS_LABEL" :key="key">
            {{ label }} {{ followup?.counts?.[key] || 0 }}
          </span>
        </div>
        <div class="toolbar" style="justify-content:flex-start;margin:8px 0 0;flex-wrap:wrap;gap:8px">
          <button type="button" class="ax-btn is-primary" :disabled="followupBusy" @click="scanFollowup(false)">
            <Icon name="up" :size="15" /> {{ followupBusy ? '扫描中…' : '扫描追问队' }}
          </button>
          <button type="button" class="ax-btn" :disabled="followupBusy" @click="scanFollowup(true)">强制发出（测试）</button>
        </div>
        <div v-if="followup?.tasks?.length" class="mem-fu-tasks">
          <div v-for="t in followup.tasks" :key="t.id" class="mem-fu-task">
            <div class="mem-fu-task-head">
              <span class="ax-chip">{{ FOLLOWUP_STATUS_LABEL[t.status] || t.status }}</span>
              <span v-if="t.role_id" class="ax-label">{{ roleName(t.role_id) }}</span>
              <button v-if="t.status === 'asked'" type="button" class="ax-btn" style="margin-left:auto" @click="answerFollowup(t)">标记已答</button>
            </div>
            <p class="mem-fu-original">{{ t.source_text || t.topic }}</p>
            <p class="ax-hint" v-if="t.source_text && t.topic">追问点：{{ t.topic }}</p>
          </div>
        </div>
        <p v-else class="ax-hint">暂无追问任务。点「扫描追问队」拉取记忆里的追问信号。</p>
      </section>

      <!-- 备份归档（阶段6，D30/D45/D46） -->
      <section class="panel mem-backup">
        <h2>备份归档</h2>
        <p class="ax-sub">手动把全部业务数据打成快照存到服务器本地；可下载迁移、可读回、可恢复（D30/D45/D46）。</p>
        <div class="seg-row">
          <div class="label">触发方式<small>备份是独立机制，不与投喂合并</small></div>
          <div class="val">手动</div>
        </div>
        <div class="seg-row">
          <div class="label">保留份数<small>超出删最旧</small></div>
          <div class="val">最近 {{ backupStatus?.keep ?? '—' }} 份 · 现有 {{ backups.length }} 份</div>
        </div>
        <div class="seg-row">
          <div class="label">存储位置<small>跟随部署迁移</small></div>
          <div class="val mem-backup-dir">{{ backupStatus?.dir || '—' }}</div>
        </div>
        <div class="toolbar" style="justify-content:flex-start;margin:12px 0 0">
          <button type="button" class="ax-btn is-primary" :disabled="backupBusy" @click="runBackup">
            <Icon name="up" :size="15" /> {{ backupBusy ? '备份中…' : '立即备份' }}
          </button>
        </div>
        <div v-if="backups.length" class="mem-bk-list">
          <div v-for="b in backups" :key="b.id" class="mem-bk-item"
               :class="{ on: backupDetail?.id === b.id }">
            <div class="mem-bk-head">
              <span class="ax-label">{{ fmtTime(b.created_at) }}</span>
              <span class="ax-chip">{{ b.total_rows }} 行</span>
              <span class="ax-label">{{ fmtSize(b.size) }}</span>
              <button type="button" class="ax-btn" style="margin-left:auto;padding:3px 9px"
                      :disabled="detailBusy" @click="showBackupDetail(b.id)">读回</button>
              <a class="ax-btn" :href="backupApi.downloadUrl(b.id)" target="_blank"
                 style="padding:3px 9px;text-decoration:none"><Icon name="download" :size="13" /> 下载</a>
            </div>
            <div v-if="b.note" class="ax-hint">{{ b.note }}</div>
            <div v-if="backupDetail?.id === b.id" class="mem-bk-detail">
              <div class="mem-bk-tables">
                <span v-for="(cnt, t) in backupDetail.manifest.table_counts" :key="t" class="ax-chip is-static">
                  {{ t }} {{ cnt }}
                </span>
              </div>
              <div v-if="backupDetail.sample?.length" class="mem-bk-sample">
                <div v-for="(s, i) in backupDetail.sample" :key="i" class="ax-hint">· {{ s.name || s.id }}</div>
              </div>
              <div class="toolbar" style="justify-content:flex-start;margin:8px 0 0;flex-wrap:wrap;gap:8px">
                <button type="button" class="ax-btn" :disabled="backupBusy" @click="restoreBackup(b.id)">
                  <Icon name="down" :size="14" /> 恢复到此快照
                </button>
                <button type="button" class="ax-btn" @click="removeBackup(b.id)">
                  <Icon name="trash" :size="14" /> 删除
                </button>
              </div>
            </div>
          </div>
        </div>
        <p v-else class="ax-hint">还没有备份。点「立即备份」生成第一份快照。</p>
        <p class="ax-hint">恢复为覆盖式操作，会先自动留一份"恢复前"安全绳快照；快照为 ZIP，可直接下载迁移到另一台机器。</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.mem-raw-result { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 10px; }
.mem-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 12px; align-items: start; }
.mem-entries-panel, .mem-raw-panel { grid-column: 1 / -1; }
.mem-count { font-size: 12px; color: var(--ax-faint); font-weight: 500; margin-left: 4px; }
.mem-raw-list { display: flex; flex-direction: column; gap: 5px; margin-top: 8px; max-height: 420px; overflow-y: auto; }
.mem-raw-item { display: flex; gap: 10px; align-items: flex-start; border: var(--line); border-radius: var(--ax-radius); padding: 6px 10px; background: var(--ax-surface); }
.mem-raw-idx { flex: 0 0 22px; height: 22px; line-height: 22px; text-align: center; border-radius: 50%; background: var(--ax-line); color: var(--ax-faint); font-size: 11px; }
.mem-raw-body { flex: 1; min-width: 0; }
.mem-raw-text { margin: 0; font-size: 13px; line-height: 1.5; white-space: pre-wrap; word-break: break-word; }
.mem-raw-meta { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 4px; }
.mem-dig-stats { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.mem-dig-stats .ax-btn { padding: 3px 9px; font-size: 11px; }
.mem-entry-filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: flex-end; margin: 8px 0 0; }
.mem-entry-filters .field { flex: 1 1 110px; margin: 0; }
.mem-entries { display: flex; flex-direction: column; gap: 6px; margin-top: 8px; max-height: 560px; overflow-y: auto; }
.mem-entry { border: var(--line); border-radius: var(--ax-radius); padding: 7px 10px; background: var(--ax-surface); }
.mem-entry-head { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 4px; }
.mem-entry-text { margin: 0; font-size: 13px; line-height: 1.5; white-space: pre-wrap; word-break: break-word; }
.mem-entry-acts { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px; }
.mem-entry-act { cursor: pointer; font-size: 11px; padding: 2px 9px; }
.act-ok { color: #16a34a; }
.ax-mark { font-size: 10px; padding: 1px 5px; border-radius: 3px; background: var(--ax-line); color: var(--ax-faint); }
.ax-mark.mark-标志 { background: #fef3c7; color: #b45309; }
.ax-mark.mark-敏感 { background: #fee2e2; color: #b91c1c; }
.ax-mark.mark-待审 { background: #fef3c7; color: #b45309; }
.mem-queue-head { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.mem-queue-list { display: flex; flex-direction: column; gap: 6px; max-height: 240px; overflow-y: auto; }
.mem-queue-item, .mem-pair-item { border: var(--line); border-radius: var(--ax-radius); padding: 7px 10px; background: var(--ax-surface); }
.mem-queue-text { margin: 0 0 4px; font-size: 12px; line-height: 1.5; white-space: pre-wrap; word-break: break-word; }
.mem-pair-score { font-size: 10px; color: var(--ax-accent); margin-bottom: 4px; }
.mem-query-opts { display: flex; flex-wrap: wrap; gap: 12px; align-items: flex-end; margin-top: 10px; }
.mem-query-opts .field { flex: 1 1 130px; margin: 0; }
.mem-check { display: inline-flex; align-items: center; gap: 6px; padding-bottom: 8px; font-size: 13px; white-space: nowrap; }
.mem-inject-text { margin-top: 12px; padding: 10px 12px; border: var(--line); border-radius: var(--ax-radius); background: var(--ax-surface); font-size: 12px; line-height: 1.65; color: var(--ax-fg); white-space: pre-wrap; word-break: break-word; max-height: 220px; overflow-y: auto; }
.mem-results { margin-top: 16px; display: flex; flex-direction: column; gap: 10px; }
.mem-hit { border: var(--line); border-radius: var(--ax-radius); padding: 10px 12px; background: var(--ax-surface); }
.mem-hit-meta { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 6px; }
.mem-hit-text { margin: 0; font-size: 13px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
.mem-score { display: inline-flex; align-items: center; gap: 6px; font-size: 11px; font-weight: 600; }
.mem-score.tone-high { color: #16a34a; }
.mem-score.tone-mid { color: #d97706; }
.mem-score.tone-low { color: var(--ax-faint); }
.mem-score-bar { display: inline-block; width: 56px; height: 5px; border-radius: 3px; background: var(--ax-line); overflow: hidden; }
.mem-score-bar i { display: block; height: 100%; background: currentColor; }
.mem-fu-counts { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0; }
.mem-fu-tasks { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; max-height: 300px; overflow-y: auto; }
.mem-fu-task { border: var(--line); border-radius: var(--ax-radius); padding: 7px 10px; background: var(--ax-surface); }
.mem-fu-task-head { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.mem-fu-original { margin: 6px 0 0; font-size: 13px; line-height: 1.55; color: var(--ax-fg); white-space: pre-wrap; word-break: break-word; }
.mem-backup-dir { font-size: 11px; word-break: break-all; font-family: var(--ax-font-mono, monospace); }
.mem-bk-list { margin-top: 12px; display: flex; flex-direction: column; gap: 8px; max-height: 320px; overflow-y: auto; }
.mem-bk-item { border: var(--line); border-radius: var(--ax-radius); padding: 9px 11px; background: var(--ax-surface); }
.mem-bk-item.on { border-color: var(--ax-accent); }
.mem-bk-head { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.mem-bk-detail { margin-top: 10px; padding-top: 10px; border-top: var(--line); }
.mem-bk-tables { display: flex; flex-wrap: wrap; gap: 5px; }
.mem-bk-tables .ax-chip { font-size: 10px; padding: 1px 7px; }
.mem-bk-sample { margin-top: 8px; }
</style>
