<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import Icon from './components/Icon.vue'
import StyleSheet from './components/StyleSheet.vue'
import ToastHost from './components/ToastHost.vue'
import { skinClass, skinVars, cycleSkin, activeSkin } from './styles/skins/state'
import { settingsApi, imagesApi, authApi } from './api/client'
import { pushToast, notifyError } from './composables/toast'
import Sheet from './components/Sheet.vue'
import './styles/assistant.css'
import './styles/extra.css'

const route = useRoute()
const router = useRouter()
const styleOpen = ref(false)
const backendOk = ref(null)

// 访问密码锁屏（仅机主访问）：后端开启 ACCESS_PIN 时，未登录先显示 PIN 输入
const locked = ref(false)
const pin = ref('')
const pinErr = ref('')
const pinBusy = ref(false)
function onUnauthorized() { locked.value = true; pin.value = ''; pinErr.value = '' }
async function submitPin() {
  if (pinBusy.value) return
  const p = pin.value.trim()
  if (!p) { pinErr.value = '请输入访问密码'; return }
  pinBusy.value = true; pinErr.value = ''
  try {
    await authApi.login(p)
    locked.value = false
    location.reload()
  } catch (e) {
    pinErr.value = e?.status === 0 ? '无法连接后端服务' : (e?.message || '访问密码不正确')
  } finally { pinBusy.value = false }
}

// 助理身份（侧栏点击编辑，存后端 agent-config，刷新不丢）
const identityOpen = ref(false)
const identity = ref({ assistant_name: 'Scrollwork', assistant_subtitle: '你的私人助理', assistant_avatar: null })
const avatarUploading = ref(false)
const avatarInput = ref(null)

async function loadIdentity() {
  try {
    const cfg = await settingsApi.agentConfig()
    identity.value = {
      assistant_name: cfg.assistant_name || 'Scrollwork',
      assistant_subtitle: cfg.assistant_subtitle || '你的私人助理',
      assistant_avatar: cfg.assistant_avatar || null,
    }
  } catch { /* 后端未连时用默认值 */ }
}

async function saveIdentity() {
  try {
    const cfg = await settingsApi.updateAgentConfig({
      assistant_name: identity.value.assistant_name,
      assistant_subtitle: identity.value.assistant_subtitle,
      assistant_avatar: identity.value.assistant_avatar,
    })
    identity.value = {
      assistant_name: cfg.assistant_name, assistant_subtitle: cfg.assistant_subtitle,
      assistant_avatar: cfg.assistant_avatar,
    }
    pushToast('助理信息已保存', 'success')
    identityOpen.value = false
  } catch (e) { notifyError(e) }
}

async function onAvatar(e) {
  const file = e.target.files?.[0]
  if (!file) return
  avatarUploading.value = true
  try { identity.value.assistant_avatar = await imagesApi.upload(file); pushToast('头像已上传，记得保存', 'success') }
  catch (err) { notifyError(err) } finally { avatarUploading.value = false; e.target.value = '' }
}

const NAV = [
  { to: '/today', label: '今日', icon: 'today', key: '1' },
  { to: '/diary', label: '日记', icon: 'diary', key: '2' },
  { to: '/favorites', label: '收藏', icon: 'bookmark', key: '3' },
  { to: '/files', label: '文件', icon: 'folder', key: '4' },
  { to: '/ledger', label: '账本', icon: 'rows', key: '5' },
  { to: '/chat', label: '聊天', icon: 'chat', key: '6' },
  { to: '/memory', label: '记忆', icon: 'memory', key: '7' },
  { to: '/import', label: '导入', icon: 'download', key: '8' },
  { to: '/settings', label: '设置', icon: 'palette', key: '9' },
]

function isTyping(t) {
  if (!t) return false
  return ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName) || t.isContentEditable
}

function onKey(e) {
  if (locked.value) return
  const mod = e.metaKey || e.ctrlKey
  if (e.defaultPrevented || mod || e.altKey || isTyping(e.target)) return
  const k = e.key
  if (k === 's' || k === 'S') { e.preventDefault(); styleOpen.value = true }
  else if (k === '[') cycleSkin(-1)
  else if (k === ']') cycleSkin(1)
  else if (k >= '1' && k <= String(NAV.length)) {
    const item = NAV[Number(k) - 1]
    if (item) router.push(item.to)
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onKey)
  window.addEventListener('va-unauthorized', onUnauthorized)
  try {
    const st = await authApi.status()
    if (st?.enabled && !st?.authed) { locked.value = true; return }
  } catch { /* 后端未连：走下面的 health 提示 */ }
  await loadIdentity()
  try {
    await settingsApi.health()
    backendOk.value = true
  } catch {
    backendOk.value = false
    pushToast('后端未连接：请在 F:\\voice-assistant\\backend 运行 run.bat', 'error', 6000)
  }
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('va-unauthorized', onUnauthorized)
})
</script>

<template>
  <div v-if="locked" class="ax-root ax-lock" :class="skinClass" :style="skinVars">
    <div class="ax-lock-card">
      <div class="ax-lock-mark">声</div>
      <h1 class="ax-lock-title">Scrollwork</h1>
      <p class="ax-lock-sub">仅限机主访问，请输入访问密码</p>
      <form class="ax-lock-form" @submit.prevent="submitPin">
        <input v-model="pin" type="password" inputmode="numeric" autocomplete="current-password"
               placeholder="访问密码" :disabled="pinBusy" />
        <button type="submit" class="ax-btn is-primary" :disabled="pinBusy">{{ pinBusy ? '验证中…' : '进入' }}</button>
      </form>
      <p v-if="pinErr" class="ax-lock-err">{{ pinErr }}</p>
    </div>
  </div>
  <div v-else class="ax-root" :class="[skinClass, { 'is-chat': route.path === '/chat' }]" :style="skinVars">
    <aside class="ax-rail">
      <button type="button" class="ax-brand ax-brand-editable" title="点击编辑助理名称、提示语、头像" @click="identityOpen = true">
        <span class="ax-brand-mark">
          <img v-if="identity.assistant_avatar" :src="identity.assistant_avatar" alt="头像" class="ax-brand-avatar" />
          <template v-else>声</template>
        </span>
        <span class="ax-brand-text">
          <b>{{ identity.assistant_name }}</b>
          <small>{{ identity.assistant_subtitle }}</small>
        </span>
        <Icon name="edit" :size="13" />
      </button>

      <nav class="ax-nav" aria-label="页面">
        <RouterLink v-for="item in NAV" :key="item.to" :to="item.to" class="ax-nav-item" active-class="is-on">
          <Icon :name="item.icon" />
          <span>{{ item.label }}</span>
          <kbd class="ax-kbd">{{ item.key }}</kbd>
        </RouterLink>
      </nav>

      <div class="ax-rail-foot">
        <button type="button" class="ax-nav-item" @click="styleOpen = true">
          <Icon name="palette" /><span>风格</span><em>{{ activeSkin.name }}</em>
        </button>
        <span class="ax-rail-ver">V1 · 本地版</span>
      </div>
    </aside>

    <div class="ax-main">
      <header class="ax-topbar">
        <button type="button" class="ax-brand is-compact ax-brand-editable" @click="identityOpen = true">
          <span class="ax-brand-mark">
            <img v-if="identity.assistant_avatar" :src="identity.assistant_avatar" alt="头像" class="ax-brand-avatar" />
            <template v-else>声</template>
          </span>
          <b>{{ identity.assistant_name }}</b>
        </button>
        <div class="ax-topbar-actions">
          <button type="button" class="ax-icon-btn" aria-label="风格" @click="styleOpen = true"><Icon name="palette" /></button>
        </div>
      </header>
      <main class="ax-content"><RouterView /></main>
    </div>

    <nav class="ax-tabbar" aria-label="页面">
      <RouterLink v-for="item in NAV.slice(0, 7)" :key="item.to" :to="item.to" class="ax-tab" active-class="is-on">
        <Icon :name="item.icon" :size="20" />
        <span>{{ item.label }}</span>
      </RouterLink>
    </nav>

    <StyleSheet :open="styleOpen" @close="styleOpen = false" />

    <Sheet :open="identityOpen" title="编辑助理信息" side="center" @close="identityOpen = false">
      <div class="field">
        <label>头像</label>
        <div class="toolbar">
          <span class="ax-brand-mark" style="width:48px;height:48px;font-size:20px">
            <img v-if="identity.assistant_avatar" :src="identity.assistant_avatar" alt="头像" class="ax-brand-avatar" />
            <template v-else>声</template>
          </span>
          <button type="button" class="ax-btn" :disabled="avatarUploading" @click="avatarInput.click()">{{ avatarUploading ? '上传中…' : '选择图片' }}</button>
          <button type="button" class="ax-btn" @click="identity.assistant_avatar = null">清除</button>
          <input ref="avatarInput" type="file" accept="image/*" class="ax-hidden" @change="onAvatar" />
        </div>
      </div>
      <div class="field"><label>名称</label><input v-model="identity.assistant_name" placeholder="Scrollwork" /></div>
      <div class="field"><label>副标题 / 提示信息</label><input v-model="identity.assistant_subtitle" placeholder="你的私人助理" /></div>
      <div class="toolbar" style="justify-content:flex-end">
        <button type="button" class="ax-btn" @click="identityOpen = false">取消</button>
        <button type="button" class="ax-btn is-primary" @click="saveIdentity">保存</button>
      </div>
    </Sheet>

    <ToastHost />
  </div>
</template>

<style scoped>
.ax-lock { display: flex; align-items: center; justify-content: center; padding: 24px; min-height: 100vh; }
.ax-lock-card { width: min(360px, 100%); background: var(--ax-surface, #fff); border: var(--line); border-radius: var(--ax-radius); padding: 26px 22px; text-align: center; box-shadow: 0 12px 32px rgba(0, 0, 0, .08); }
.ax-lock-mark { width: 54px; height: 54px; margin: 0 auto 12px; display: grid; place-items: center; border-radius: 16px; background: var(--ax-accent); color: var(--ax-accent-fg, #fff); font-size: 22px; font-weight: 700; }
.ax-lock-title { margin: 0 0 4px; font-size: 20px; }
.ax-lock-sub { margin: 0 0 16px; color: var(--ax-muted); font-size: 13px; }
.ax-lock-form { display: flex; gap: 8px; }
.ax-lock-form input { flex: 1; min-width: 0; }
.ax-lock-err { margin: 10px 0 0; color: #c0392b; font-size: 13px; }
</style>
