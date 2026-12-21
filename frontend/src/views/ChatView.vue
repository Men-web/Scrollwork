<script setup>
import { ref, onMounted, nextTick } from 'vue'
import Icon from '../components/Icon.vue'
import Sheet from '../components/Sheet.vue'
import { sessionsApi, filesApi, settingsApi } from '../api/client'
import { ui, setLastSession } from '../stores/ui'
import { formatTime } from '../composables/utils'
import { pushToast, notifyError } from '../composables/toast'

const sessions = ref([])
const current = ref(null)
const messages = ref([])
const text = ref('')
const sending = ref(false)
const files = ref([])
const pickedIds = ref([])
const msgsEl = ref(null)
const filePickerOpen = ref(false)

async function loadSessions() {
  try {
    sessions.value = await sessionsApi.list()
    const target = sessions.value.find((s) => s.id === ui.lastSessionId)
    if (target) await openSession(target, false)
    else if (sessions.value.length) await openSession(sessions.value[0], false)
    else await newSession()
  } catch (e) { notifyError(e) }
}

async function openSession(s, persist = true) {
  current.value = s
  if (persist) setLastSession(s.id)
  await loadMessages()
}

async function loadMessages() {
  if (!current.value) return
  try {
    const res = await sessionsApi.messages(current.value.id, { limit: 200 })
    messages.value = res.items
    await nextTick()
    if (msgsEl.value) msgsEl.value.scrollTop = msgsEl.value.scrollHeight
  } catch (e) { notifyError(e) }
}

async function newSession() {
  try {
    const s = await sessionsApi.create({ name: `会话 ${sessions.value.length + 1}` })
    sessions.value.unshift(s)
    await openSession(s)
    pushToast('已新建会话', 'success')
  } catch (e) { notifyError(e) }
}

const renameOpen = ref(false)
const renameDraft = ref('')
function openRename() {
  if (!current.value) return
  renameDraft.value = current.value.name || ''
  renameOpen.value = true
}
async function saveRename() {
  if (!current.value) return
  try {
    const s = await sessionsApi.rename(current.value.id, renameDraft.value.trim() || '新会话')
    current.value = { ...current.value, name: s.name }
    const i = sessions.value.findIndex((x) => x.id === s.id)
    if (i >= 0) sessions.value[i] = { ...sessions.value[i], name: s.name }
    renameOpen.value = false
    pushToast('会话已重命名', 'success')
  } catch (e) { notifyError(e) }
}

function sessName(s) { return s?.name || '新会话' }

async function send() {
  if (!text.value.trim() || sending.value || !current.value) return
  sending.value = true
  const content = text.value
  text.value = ''
  const fileIds = [...pickedIds.value]
  pickedIds.value = []
  try {
    const res = await sessionsApi.chat(current.value.id, { content, file_ids: fileIds })
    messages.value.push({ id: 'tmp_' + Date.now(), role: 'user', content, kind: 'body', created_at: new Date().toISOString() })
    messages.value.push(res.message)
    await nextTick()
    if (msgsEl.value) msgsEl.value.scrollTop = msgsEl.value.scrollHeight
  } catch (e) {
    notifyError(e)
    text.value = content
  } finally { sending.value = false }
}

async function onKey(e) {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); await send() }
}

async function loadFiles() {
  try { files.value = (await filesApi.list({ limit: 100 })).items }
  catch (e) { notifyError(e) }
}

function toggleFile(id) {
  const i = pickedIds.value.indexOf(id)
  if (i >= 0) pickedIds.value.splice(i, 1)
  else pickedIds.value.push(id)
}

async function onVoice(e) {
  const file = e.target.files?.[0]
  if (!file || !current.value) return
  try {
    const res = await sessionsApi.voice(current.value.id, file)
    await loadMessages()
    if (res.audio_url) new Audio(res.audio_url.startsWith('http') ? res.audio_url : location.origin + res.audio_url).play()
    pushToast('语音链路已跑通', 'success')
  } catch (err) { notifyError(err) }
  e.target.value = ''
}

// ---- 当前会话的角色提示词（快捷编辑，与设置页共用同一接口）----
const roleOpen = ref(false)
const roleDraft = ref('')
const roleSaving = ref(false)
const rolePreview = ref('')   // 保存后的最终 system，只读展示

function openRoleEditor() {
  if (!current.value) return
  roleDraft.value = current.value.role_prompt || ''
  rolePreview.value = ''
  roleOpen.value = true
}

async function saveRole() {
  if (!current.value || roleSaving.value) return
  roleSaving.value = true
  try {
    const text = roleDraft.value.trim()
    const s = await settingsApi.updateRolePrompt(current.value.id, text || null)
    // 接口只回 {id, role_prompt}，只合并这一字段，不覆盖整个会话对象
    current.value = { ...current.value, role_prompt: s.role_prompt }
    const i = sessions.value.findIndex((x) => x.id === s.id)
    if (i >= 0) sessions.value[i] = { ...sessions.value[i], role_prompt: s.role_prompt }
    pushToast(text ? '已保存该会话的角色提示词' : '已清除，回退到通用角色段', 'success')
    const pv = await settingsApi.preview(s.id)
    rolePreview.value = pv.text
  } catch (e) { notifyError(e) }
  finally { roleSaving.value = false }
}

onMounted(async () => { await Promise.all([loadSessions(), loadFiles()]) })
</script>

<template>
  <div class="chat-wrap">
    <div class="chat-head">
      <strong class="ax-h2">聊天</strong>
      <button type="button" class="ax-btn" :disabled="!current" title="重命名会话" @click="openRename"><Icon name="edit" :size="14" />{{ sessName(current) }}</button>
      <span class="grow" style="flex:1" />
      <button type="button" class="ax-btn" :disabled="!current" :title="current?.role_prompt ? '编辑该会话的角色提示词' : '为该会话设置专属角色提示词'" @click="openRoleEditor">
        <Icon name="edit" :size="15" />角色
      </button>
      <select :value="current?.id" @change="openSession(sessions.find(s=>s.id===$event.target.value))" class="ax-btn" style="padding:6px 10px">
        <option v-for="s in sessions" :key="s.id" :value="s.id">{{ sessName(s) }}</option>
      </select>
      <button type="button" class="ax-btn is-primary" @click="newSession"><Icon name="plus" :size="15" />新建</button>
    </div>

    <div ref="msgsEl" class="chat-msgs">
      <template v-for="m in messages" :key="m.id">
        <div v-if="m.kind==='trigger'" class="bubble trigger">触发：{{ formatTime(m.created_at) }}</div>
        <div v-else class="bubble" :class="m.role">{{ m.content }}</div>
      </template>
      <div v-if="!messages.length" class="empty">
        <Icon name="chat" :size="40" />
        <div class="ax-h2">开始对话</div>
      </div>
    </div>

    <div class="file-attach" v-if="pickedIds.length">
      <span v-for="id in pickedIds" :key="id" class="chip on">{{ files.find(f=>f.id===id)?.name || id }}
        <button type="button" class="ax-icon-btn" style="width:16px;height:16px" @click="toggleFile(id)"><Icon name="x" :size="11" /></button>
      </span>
    </div>

    <div class="chat-input">
      <button type="button" class="ax-icon-btn" aria-label="点名文件" @click="loadFiles(); filePickerOpen = true"><Icon name="clip" /></button>
      <textarea v-model="text" placeholder="说点什么…（Enter 发送，Shift+Enter 换行）" @keydown="onKey" />
      <button type="button" class="ax-icon-btn" aria-label="语音" @click="voiceInput.click()"><Icon name="mic" /></button>
      <input ref="voiceInput" type="file" accept="audio/*" class="ax-hidden" @change="onVoice" />
      <button type="button" class="ax-btn is-primary" :disabled="sending || !text.trim()" @click="send">
        <Icon name="send" :size="16" />{{ sending ? '发送中' : '发送' }}
      </button>
    </div>

    <Sheet :open="filePickerOpen" title="点名文件（本轮有效）" side="center" @close="filePickerOpen=false">
      <p class="ax-sub">选中的文件会随下一条消息一起读取，用完即弃、不进记忆。</p>
      <div v-if="files.length" class="chips">
        <button v-for="f in files" :key="f.id" type="button" class="chip" :class="{on: pickedIds.includes(f.id)}" @click="toggleFile(f.id)">
          <Icon name="doc" :size="14" />{{ f.name }}
        </button>
      </div>
      <div v-else class="ax-hint">还没有文件，请先到「文件」页上传。</div>
      <div class="toolbar" style="justify-content:flex-end">
        <button type="button" class="ax-btn is-primary" @click="filePickerOpen=false">完成（{{ pickedIds.length }}）</button>
      </div>
    </Sheet>

    <Sheet :open="roleOpen" title="本会话的角色提示词" side="center" @close="roleOpen=false">
      <p class="ax-sub">只作用于当前会话，发送消息时覆盖通用「角色」段；留空则使用通用角色段。完整配置（四段开关、工具）在「设置」页。</p>
      <div class="field">
        <textarea v-model="roleDraft" placeholder="例：你的名字是小声，回答简短、口语化。" />
      </div>
      <div class="toolbar" style="margin-bottom:0">
        <button type="button" class="ax-btn is-primary" :disabled="roleSaving" @click="saveRole">{{ roleSaving ? '保存中…' : '保存并查看生效结果' }}</button>
        <button type="button" class="ax-btn" @click="roleOpen=false">关闭</button>
      </div>
      <template v-if="rolePreview">
        <div class="ax-hint">保存后实际注入的 system prompt：</div>
        <pre class="preview-text role-preview">{{ rolePreview }}</pre>
      </template>
    </Sheet>

    <Sheet :open="renameOpen" title="重命名会话" side="center" @close="renameOpen=false">
      <div class="field"><label>会话名称</label><input v-model="renameDraft" placeholder="给它起个名字" @keyup.enter="saveRename" /></div>
      <div class="toolbar" style="justify-content:flex-end">
        <button type="button" class="ax-btn" @click="renameOpen=false">取消</button>
        <button type="button" class="ax-btn is-primary" @click="saveRename">保存</button>
      </div>
    </Sheet>
  </div>
</template>
