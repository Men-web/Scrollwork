<script setup>
import { ref, onMounted, watch } from 'vue'
import { RouterLink } from 'vue-router'
import Icon from '../components/Icon.vue'
import { settingsApi, sessionsApi, memoryApi } from '../api/client'
import { activeSkin, setSkin, setDensity } from '../styles/skins/state'
import { skins } from '../styles/skins/registry'
import { ui } from '../stores/ui'
import { pushToast, notifyError } from '../composables/toast'

const segments = ref([])
const agentCfg = ref({ max_output_tokens: null, agent_provider: 'openai_compatible', asr_provider: 'openai_compatible', tts_provider: 'openai_compatible' })
const saving = ref(false)

// 记忆内核（prism）：前端填 API，不碰终端环境变量
const prismCfg = ref({ provider: 'mcp', base_url: '', model: '', timeout: 120,
  api_key_set: false, prism_home: '', data_dir: '', configured: false })
const prismKey = ref('')
const prismSaving = ref(false)

// 记忆系统提示词：只读函数说明（提示词内容由机主手动改文件，前端不再编辑）
const memPrompts = ref([])
const promptsDir = ref('')
async function loadPrompts() {
  try {
    const out = await memoryApi.prompts()
    memPrompts.value = out.items || []
    promptsDir.value = out.dir || ''
  } catch (e) { notifyError(e) }
}
function promptSource(key) {
  const p = memPrompts.value.find(x => x.key === key)
  return p?.source === 'custom' ? '已自定义' : '内置默认'
}
// 两段提示词各自驱动的函数（说明表，不展示提示词正文）
const PROMPT_FUNCS = {
  dig: [
    { fn: '_gate_check() · 闸门1', desc: 'quote 必须逐字出现在原料里，命中不了贴「待审」' },
    { fn: '_gate_check() · 闸门2', desc: '推断/不确定自标为 true 或命中推断词 → 待审' },
    { fn: '_gate_check() · 结论检查', desc: 'type=结论 需 ≥3 个不同日期证据，否则待审' },
    { fn: '_gate_check() · require_bits', desc: '真实模型缺 is_user_quote / is_sensitive → 待审' },
    { fn: '_gate_check() · is_sensitive', desc: '敏感只贴标签，不拦截' },
    { fn: '_out_to_entry()', desc: '把模型 JSON 的 content/happened/persons 转成条目并落 md' },
    { fn: 'run_outputs() → _write_questions()', desc: 'gaps 落进追问队（带原文 source_text）' },
  ],
  judge: [
    { fn: 'JudgeProvider', desc: 'P3 候选对「值不值得推给机主看」，回 push true/false + 理由' },
    { fn: 'pairs.refresh()', desc: 'TF-IDF 算候选对 + 日期加分，分数只排序不作事实认定' },
    { fn: '硬线 / 软线', desc: '硬线 0.5 直接进队，软线 0.2 交 Judge；模型失败不影响硬线' },
  ],
}
async function savePrism() {
  if (prismSaving.value) return
  prismSaving.value = true
  try {
    const body = {
      provider: prismCfg.value.provider,
      base_url: prismCfg.value.base_url,
      model: prismCfg.value.model,
      timeout: Number(prismCfg.value.timeout) || 120,
      prism_home: prismCfg.value.prism_home,
      data_dir: prismCfg.value.data_dir,
    }
    if (prismKey.value) body.api_key = prismKey.value
    const out = await memoryApi.updateLlmConfig(body)
    prismCfg.value = out
    prismKey.value = ''
    pushToast(out.configured ? '记忆内核已保存并启用真实模型' : '已保存（端点/模型未填全，prism 将拒绝出网）', 'success')
  } catch (e) { notifyError(e) }
  finally { prismSaving.value = false }
}
async function clearPrismKey() {
  try {
    prismCfg.value = await memoryApi.updateLlmConfig({ api_key: '' })
    prismKey.value = ''
    pushToast('已清空 API Key', 'success')
  } catch (e) { notifyError(e) }
}

// 提示词视角：选中会话 = 看该会话的角色提示词 + 专属工具；空 = 通用
const sessions = ref([])
const selectedSid = ref('')
const tools = ref([])
const preview = ref({ text: '', breakdown: [] })
const showPreview = ref(false)

// 工具编辑草稿
const newTool = ref({ tool_key: '', name: '', description: '', order: 0 })

const SEG_LABEL = { system: '系统提示词', role: '角色提示词', memory: '记忆', tool: '工具' }

async function load() {
  try {
    const [segs, cfg, sess, prism] = await Promise.all([
      settingsApi.segments(), settingsApi.agentConfig(), sessionsApi.list(), memoryApi.llmConfig(),
    ])
    segments.value = segs.sort((a, b) => a.order - b.order)
    agentCfg.value = cfg
    sessions.value = sess
    prismCfg.value = prism
  } catch (e) { notifyError(e) }
  await loadPrompts()
  await loadView()
}

async function loadView() {
  try {
    const [tls, pv] = await Promise.all([
      settingsApi.tools(selectedSid.value || undefined),
      settingsApi.preview(selectedSid.value || undefined),
    ])
    tools.value = tls
    preview.value = pv
  } catch (e) { notifyError(e) }
}

watch(selectedSid, loadView)

async function refreshPreview() {
  try { preview.value = await settingsApi.preview(selectedSid.value || undefined) }
  catch (e) { notifyError(e) }
}

async function saveSegment(s) {
  try {
    await settingsApi.updateSegment(s.id, { content: s.content, enabled: s.enabled, order: s.order })
    pushToast(`${SEG_LABEL[s.segment_type]} 已保存`, 'success')
    await refreshPreview()
  } catch (e) { notifyError(e) }
}

// 段顺序重排后统一落库（拖动 + 上下箭头共用）：按当前数组位置重写 order
async function persistOrder() {
  const list = segments.value.map((s, i) => ({ ...s, order: i }))
  segments.value = list
  try {
    await Promise.all(list.map((s) => settingsApi.updateSegment(s.id, { order: s.order })))
    await refreshPreview()
  } catch (e) { notifyError(e); await load() }
}

async function move(s, dir) {
  const i = segments.value.findIndex((x) => x.id === s.id)
  const j = i + dir
  if (j < 0 || j >= segments.value.length) return
  const arr = segments.value.slice()
  const [item] = arr.splice(i, 1)
  arr.splice(j, 0, item)
  segments.value = arr
  await persistOrder()
}

// HTML5 拖动排序（D36）
const dragIndex = ref(null)
function onDragStart(e, idx) {
  dragIndex.value = idx
  e.dataTransfer.effectAllowed = 'move'
  if (e.dataTransfer.setData) e.dataTransfer.setData('text/plain', String(idx))
}
function onDragOver(e, idx) {
  e.preventDefault()
  e.dataTransfer.dropEffect = 'move'
}
function onDrop(e, idx) {
  e.preventDefault()
  const from = dragIndex.value
  dragIndex.value = null
  if (from === null || from === idx) return
  const arr = segments.value.slice()
  const [item] = arr.splice(from, 1)
  arr.splice(idx, 0, item)
  segments.value = arr
  persistOrder()
}

async function saveRolePrompt() {
  if (!selectedSid.value) return
  const s = sessions.value.find(x => x.id === selectedSid.value)
  try {
    await settingsApi.updateRolePrompt(selectedSid.value, s?.role_prompt ?? '')
    pushToast('该会话角色提示词已保存，已刷新预览', 'success')
    await refreshPreview()
  } catch (e) { notifyError(e) }
}

async function updateTool(t, patch) {
  try {
    await settingsApi.updateTool(t.id, patch)
    Object.assign(t, patch)
    await refreshPreview()
  } catch (e) { notifyError(e) }
}

async function saveToolDescription(t) {
  try {
    await settingsApi.updateTool(t.id, { description: t.description })
    pushToast(`「${t.name}」描述已保存`, 'success')
    await refreshPreview()
  } catch (e) { notifyError(e) }
}

async function addTool() {
  if (!newTool.value.tool_key.trim()) { pushToast('请填工具标识', 'error'); return }
  try {
    await settingsApi.addTool({
      ...newTool.value,
      session_id: selectedSid.value || null,
      order: Number(newTool.value.order) || 0,
    })
    newTool.value = { tool_key: '', name: '', description: '', order: 0 }
    pushToast('工具已添加', 'success')
    await loadView()
  } catch (e) { notifyError(e) }
}

async function removeTool(t) {
  try {
    await settingsApi.removeTool(t.id)
    pushToast(`已删除「${t.name}」`, 'success')
    await loadView()
  } catch (e) { notifyError(e) }
}

async function saveAgent() {
  saving.value = true
  try {
    const body = {
      max_output_tokens: agentCfg.value.max_output_tokens ? Number(agentCfg.value.max_output_tokens) : null,
      agent_provider: agentCfg.value.agent_provider,
      asr_provider: agentCfg.value.asr_provider,
      tts_provider: agentCfg.value.tts_provider,
    }
    await settingsApi.updateAgentConfig(body)
    pushToast('Agent 配置已保存', 'success')
  } catch (e) { notifyError(e) } finally { saving.value = false }
}

const currentRolePrompt = () => {
  const s = sessions.value.find(x => x.id === selectedSid.value)
  return s?.role_prompt ?? ''
}

onMounted(load)
</script>

<template>
  <div class="ax-page">
    <div class="ax-page-head">
      <h1 class="ax-h1">设置</h1>
      <div class="ax-head-actions">
        <RouterLink to="/import" class="ax-btn is-primary"><Icon name="download" :size="16" />数据导入</RouterLink>
      </div>
    </div>

    <!-- 视角选择：通用 / 某个会话（人设） -->
    <section class="panel" style="margin-bottom:16px">
      <div class="seg-row" style="border-bottom:0">
        <div class="label">配置视角<small>选择某会话 = 编辑该人设的角色提示词与专属工具（D23 人设=会话）</small></div>
        <select v-model="selectedSid" style="max-width:320px;padding:8px 10px;border:var(--line);border-radius:var(--ax-radius-sm);background:var(--ax-surface);color:var(--ax-fg);font:inherit">
          <option value="">通用（所有会话共用）</option>
          <option v-for="s in sessions" :key="s.id" :value="s.id">
            {{ s.role_id ? '人设会话' : '会话' }} · {{ s.id.slice(0,8) }}
          </option>
        </select>
      </div>
      <p class="ax-hint">当前视角：<b>{{ selectedSid ? selectedSid.slice(0,8) : '通用' }}</b>。工具与角色提示词的改动会即时反映在下方预览。</p>
    </section>

    <div class="settings-grid">
      <!-- 左列：提示词四段 + 角色提示词 + 工具管理 -->
      <div style="display:grid;gap:16px;align-content:start">
        <!-- 提示词 4 段 -->
        <section class="panel">
          <div style="display:flex;align-items:center;justify-content:space-between">
            <h2>提示词四段</h2>
            <button type="button" class="ax-btn" @click="showPreview = !showPreview">
              {{ showPreview ? '收起预览' : '查看最终拼接' }}
            </button>
          </div>
          <p class="ax-sub">每段可编辑 / 启停 / 拖动排序（拖手柄 ⋮⋮ 或用箭头）；仅角色段随会话变，其余三段共用（D42）</p>
          <div v-for="(s, idx) in segments" :key="s.id" class="segment-item"
               draggable="true" :class="{ dragging: dragIndex === idx }"
               @dragstart="onDragStart($event, idx)" @dragover="onDragOver($event, idx)" @drop="onDrop($event, idx)" @dragend="dragIndex = null">
            <div class="segment-head">
              <span class="drag-handle" title="拖动排序">⋮⋮</span>
              <span class="type-badge">{{ SEG_LABEL[s.segment_type] || s.segment_type }}</span>
              <span v-if="s.segment_type === 'role'" class="bd-src">随会话</span>
              <span v-else class="ax-hint" style="font-size:11px">共用</span>
              <label class="switch-line" :title="'控制该段是否注入 system prompt'">
                <input type="checkbox" v-model="s.enabled" @change="saveSegment(s)" />
                <span class="switch-track"><i></i></span>
                <span>注入</span>
              </label>
              <span class="grow" style="flex:1" />
              <div class="seg-order">
                <button type="button" aria-label="上移" :disabled="idx===0" @click="move(s,-1)"><Icon name="up" :size="13" /></button>
                <span class="ax-meta">{{ s.order }}</span>
                <button type="button" aria-label="下移" :disabled="idx===segments.length-1" @click="move(s,1)"><Icon name="down" :size="13" /></button>
              </div>
            </div>
            <textarea v-model="s.content" />
            <div class="toolbar" style="justify-content:flex-end;margin:0">
              <button type="button" class="ax-btn" @click="saveSegment(s)">保存这段</button>
            </div>
          </div>
          <p v-if="!segments.length" class="ax-hint">未读到提示词段，请确认后端已启动。</p>

          <!-- 最终拼接预览 -->
          <div v-if="showPreview" class="preview-box">
            <div class="preview-head">
              <span>最终 system prompt（实时拼接，{{ preview.breakdown?.length || 0 }} 段注入）</span>
            </div>
            <div class="breakdown">
              <div v-for="b in preview.breakdown" :key="b.segment_type" class="bd-row" :class="{ off: !b.injected }" :title="b.content">
                <span class="bd-badge">{{ b.label }}</span>
                <span class="bd-state">{{ b.injected ? '注入' : '跳过' }}</span>
                <span v-if="b.source === 'session'" class="bd-src">会话覆盖</span>
                <span v-if="b.source === 'injected'" class="bd-src">记忆注入</span>
                <span class="bd-scope">{{ b.scope === 'session' ? '随会话' : '共用' }}</span>
              </div>
            </div>
            <div v-if="preview.enabled_tools?.length" class="tool-preview">
              <span class="ax-hint">启用工具（{{ preview.enabled_tools.length }}，由 dsh 自动发给模型，不写进段——D37）：</span>
              <div v-for="t in preview.enabled_tools" :key="t.tool_key" class="tool-preview-row">
                <code>{{ t.tool_key }}</code><span>{{ t.name }}：{{ t.description }}</span>
              </div>
            </div>
            <pre class="preview-text">{{ preview.text || '（无内容）' }}</pre>
          </div>
        </section>

        <!-- 角色提示词（按会话） -->
        <section class="panel">
          <h2>角色提示词（按会话/人设）</h2>
          <p class="ax-sub">非空时覆盖上方「角色提示词」段；换会话即换人设（D23/D42）</p>
          <template v-if="selectedSid">
            <div class="field">
              <label>该会话的角色提示词（留空则回退到全局角色段）</label>
              <textarea
                :value="currentRolePrompt()"
                placeholder="例：你的名字是小声，说话自然、口语化…"
                @input="sessions.find(x => x.id === selectedSid).role_prompt = $event.target.value"
              />
            </div>
            <div class="toolbar" style="justify-content:flex-end;margin:0">
              <button type="button" class="ax-btn is-primary" @click="saveRolePrompt">保存该会话角色提示词</button>
            </div>
          </template>
          <p v-else class="ax-hint">请先在上方选择一个会话，即可为它单独编辑角色提示词。</p>
        </section>

        <!-- 工具管理 -->
        <section class="panel">
          <h2>工具（逐项开关 / 改描述 / 分角色）</h2>
          <p class="ax-sub">每个工具独立开关；改描述即时生效；「归属」为某会话时仅该人设可见</p>
          <div class="tool-list">
            <div v-for="t in tools" :key="t.id" class="tool-row">
              <div class="tool-row-head">
                <label class="switch-line" :title="'控制该工具是否注入'">
                  <input type="checkbox" :checked="t.enabled" @change="updateTool(t, { enabled: $event.target.checked })" />
                  <span class="switch-track"><i></i></span>
                </label>
                <b>{{ t.name }}</b>
                <code class="tool-key">{{ t.tool_key }}</code>
                <span class="tool-scope" :class="{ personal: !!t.session_id }">
                  {{ t.session_id ? '会话专属' : '通用' }}
                </span>
                <span class="grow" style="flex:1" />
                <button type="button" class="ax-icon-btn" title="删除工具" @click="removeTool(t)"><Icon name="trash" :size="14" /></button>
              </div>
              <div class="tool-desc">
                <input :value="t.description" placeholder="工具描述（会写进 system prompt）"
                  @input="t.description = $event.target.value" @blur="saveToolDescription(t)" />
              </div>
            </div>
          </div>
          <p v-if="!tools.length" class="ax-hint">当前视角没有工具，可在下方新增。</p>

          <!-- 新增工具 -->
          <div class="add-tool">
            <div class="field-row">
              <div class="field"><label>标识 key</label><input v-model="newTool.tool_key" placeholder="如 memory__query" /></div>
              <div class="field"><label>名称</label><input v-model="newTool.name" placeholder="如 查询记忆" /></div>
            </div>
            <div class="field"><label>描述</label><input v-model="newTool.description" placeholder="这个工具能做什么" /></div>
            <div class="toolbar" style="justify-content:space-between;margin:0">
              <span class="ax-hint">将添加到：{{ selectedSid ? '当前会话专属' : '通用' }}</span>
              <button type="button" class="ax-btn is-primary" @click="addTool">添加工具</button>
            </div>
          </div>
        </section>
      </div>

      <div style="display:grid;gap:16px;align-content:start">
        <!-- 记忆内核（prism）：前端填 API -->
        <section class="panel">
          <h2>记忆内核（prism）</h2>
          <p class="ax-sub">在这里填 LLM 端点与密钥；保存后后端即时生效并写回本机配置，不需要动终端环境变量。</p>
          <div class="seg-row">
            <div class="label">记忆 provider<small>真实 prism 内核（mcp）</small></div>
            <div class="seg">
              <button type="button" class="on" disabled>mcp 真实内核</button>
            </div>
          </div>
          <div class="field" style="margin-top:10px">
            <label>LLM Base URL（OpenAI 兼容，含 /v1）</label>
            <input v-model="prismCfg.base_url" placeholder="https://your-endpoint/v1" />
          </div>
          <div class="field">
            <label>模型名</label>
            <input v-model="prismCfg.model" placeholder="如 gpt-4o-mini / deepseek-chat" />
          </div>
          <div class="field">
            <label>API Key<small>{{ prismCfg.api_key_set ? '已设置；留空则保持不变' : '未设置' }}</small></label>
            <input v-model="prismKey" type="password" autocomplete="off" placeholder="留空 = 不改动" />
          </div>
          <div class="field-row">
            <div class="field"><label>超时（秒）</label><input v-model="prismCfg.timeout" inputmode="numeric" /></div>
            <div class="field"><label>prism 目录</label><input v-model="prismCfg.prism_home" placeholder="prism 包所在目录" /></div>
          </div>
          <div class="field">
            <label>记忆落盘目录</label>
            <input v-model="prismCfg.data_dir" placeholder="留空 = prism/data" />
          </div>
          <p class="ax-hint">状态：{{ prismCfg.configured ? '端点与模型已配齐，可出网' : '未配齐（prism 拒绝出网，只用离线挖掘）' }}；密钥不会回显。</p>
          <div class="toolbar" style="justify-content:flex-start;margin:0;flex-wrap:wrap;gap:8px">
            <button type="button" class="ax-btn is-primary" :disabled="prismSaving" @click="savePrism">
              {{ prismSaving ? '保存中…' : '保存并启用' }}
            </button>
            <button v-if="prismCfg.api_key_set" type="button" class="ax-btn" @click="clearPrismKey">清空 Key</button>
          </div>
        </section>

        <!-- 记忆系统提示词：只读函数说明（正文由机主手动改文件） -->
        <section class="panel">
          <h2>记忆系统提示词 · 函数说明</h2>
          <p class="ax-sub">提示词正文由你手动改文件，此处只说明每段驱动哪些函数。落盘目录：<code>{{ promptsDir || '（后端未返回）' }}</code></p>
          <div v-for="p in memPrompts" :key="p.key" class="mem-fn-item">
            <div class="mem-fn-head">
              <b>{{ p.label }}</b>
              <code class="tool-key">{{ p.file }}</code>
              <span class="bd-src" :class="{ custom: p.source === 'custom' }">{{ promptSource(p.key) }}</span>
            </div>
            <table class="mem-fn-table">
              <thead><tr><th>函数</th><th>作用</th></tr></thead>
              <tbody>
                <tr v-for="f in (PROMPT_FUNCS[p.key] || [])" :key="f.fn">
                  <td><code>{{ f.fn }}</code></td><td>{{ f.desc }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-if="!memPrompts.length" class="ax-hint">未读到记忆提示词，请确认后端已启动。</p>
        </section>

        <!-- Agent 旋钮 -->
        <section class="panel">
          <h2>Agent 与语音</h2>
          <p class="ax-sub">全部走真实模型；Agent 复用记忆内核的 deepseek 配置，语音端点填后端 .env</p>
          <div class="seg-row">
            <div class="label">Agent provider<small>唯一入口，锁版本（D168）</small></div>
            <div class="seg">
              <button type="button" :class="{on:agentCfg.agent_provider==='openai_compatible'}" @click="agentCfg.agent_provider='openai_compatible'">兼容端点</button>
              <button type="button" :class="{on:agentCfg.agent_provider==='dsh'}" @click="agentCfg.agent_provider='dsh'">dsh</button>
            </div>
          </div>
          <div class="seg-row">
            <div class="label">ASR provider<small>语音识别</small></div>
            <div class="seg">
              <button type="button" class="on" disabled>兼容端点</button>
            </div>
          </div>
          <div class="seg-row">
            <div class="label">TTS provider<small>语音播报</small></div>
            <div class="seg">
              <button type="button" class="on" disabled>兼容端点</button>
            </div>
          </div>
          <div class="field" style="margin-top:10px">
            <label>每次输出长度上限（token，留空则用默认）</label>
            <input v-model="agentCfg.max_output_tokens" inputmode="numeric" placeholder="留空=默认" />
          </div>
          <div class="toolbar" style="justify-content:flex-end;margin:0">
            <button type="button" class="ax-btn is-primary" :disabled="saving" @click="saveAgent">保存 Agent 配置</button>
          </div>
        </section>

        <!-- 外观（本地） -->
        <section class="panel">
          <h2>外观</h2>
          <p class="ax-sub">存本机，不影响数据</p>
          <div class="chips">
            <button v-for="s in skins" :key="s.id" type="button" class="chip" :class="{on:activeSkin.id===s.id}" @click="setSkin(s.id)">{{ s.name }}</button>
          </div>
          <div class="seg-row">
            <div class="label">间距密度</div>
            <div class="seg">
              <button type="button" :class="{on:ui.density==='cozy'}" @click="setDensity('cozy')">舒适</button>
              <button type="button" :class="{on:ui.density==='compact'}" @click="setDensity('compact')">紧凑</button>
            </div>
          </div>
        </section>

        <!-- 后端地址 -->
        <section class="panel">
          <h2>后端地址</h2>
          <p class="ax-sub">同域部署留空；异机访问填 http://IP:8000</p>
          <div class="field" style="margin:0">
            <input v-model="ui.apiBase" placeholder="留空 = 同域" />
          </div>
          <p class="ax-hint">当前请求走 /api 相对路径，由开发服务器代理；生产同域部署无需填写。</p>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.mem-fn-item { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--line); }
.mem-fn-item:first-of-type { border-top: 0; padding-top: 0; margin-top: 0; }
.mem-fn-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 6px; }
.mem-fn-table { width: 100%; border-collapse: collapse; font-size: 11px; }
.mem-fn-table th, .mem-fn-table td { text-align: left; padding: 5px 7px; border-bottom: 1px solid var(--line); vertical-align: top; }
.mem-fn-table th { color: var(--ax-faint); font-weight: 600; }
.mem-fn-table td:first-child { width: 42%; white-space: nowrap; }
.mem-fn-table td code { color: var(--ax-accent); font-size: 11px; }
.bd-src.custom { color: #d97706; }
</style>
