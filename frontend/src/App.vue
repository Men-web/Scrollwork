<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import Icon from './components/Icon.vue'
import StyleSheet from './components/StyleSheet.vue'
import ToastHost from './components/ToastHost.vue'
import ConfirmHost from './components/ConfirmHost.vue'
import LightboxHost from './components/LightboxHost.vue'
import CommandPalette from './components/CommandPalette.vue'
import SyncBanner from './components/SyncBanner.vue'
import { skinClass, skinVars, cycleSkin, activeSkin } from './styles/skins/state'
import { settingsApi, imagesApi, authApi } from './api/client'
import { pushToast, notifyError } from './composables/toast'
import { runRefresh } from './composables/refresh'
import { handleAndroidBack } from './composables/androidBack'
import Sheet from './components/Sheet.vue'
import './styles/assistant.css'
import './styles/extra.css'

const route = useRoute()
const router = useRouter()
const styleOpen = ref(false)
const cmdOpen = ref(false)
const backendOk = ref(null)
const mainEl = ref(null)

// 访问密码锁屏（仅机主访问）：后端开启 ACCESS_PIN 时，未登录先显示 PIN 输入
const locked = ref(false)
const pin = ref('')
const pinErr = ref('')
const pinBusy = ref(false)
function onUnauthorized() { locked.value = true; pin.value = ''; pinErr.value = '' }
// 设置页（静态页）通过事件复用这张"编辑助理信息"抽屉
function onOpenIdentity() { identityOpen.value = true }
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
    window.dispatchEvent(new CustomEvent('va-identity-saved'))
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
  { to: '/today', label: '总览', icon: 'today', key: '1' },
  { to: '/diary', label: '日记', icon: 'diary', key: '2' },
  { to: '/favorites', label: '收藏', icon: 'bookmark', key: '3' },
  { to: '/ledger', label: '账本', icon: 'rows', key: '4' },
  { to: '/chat', label: '聊天', icon: 'chat', key: '5' },
  { to: '/todos', label: '代办', icon: 'check', key: '6' },
  { to: '/settings', label: '设置', icon: 'palette', key: '7' },
  { to: '/import', label: '导入', icon: 'download', key: '8' },
  { to: '/screen-time', label: '屏幕时间', icon: 'clock', key: '9' },
]

function isTyping(t) {
  if (!t) return false
  return ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName) || t.isContentEditable
}

function onKey(e) {
  if (locked.value) return
  const mod = e.metaKey || e.ctrlKey
  // Ctrl/⌘ + K 或 / 打开命令面板（要抢在"带修饰键就忽略"的判断前面）
  if ((mod && (e.key === 'k' || e.key === 'K')) || (!mod && !e.altKey && e.key === '/' && !isTyping(e.target))) {
    e.preventDefault()
    cmdOpen.value = !cmdOpen.value
    return
  }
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

// ---- 页面过渡：按导航顺序决定往左还是往右滑 ----
const navIndex = (path) => NAV.findIndex((n) => path.startsWith(n.to))
const pageTransition = ref('ax-page')

watch(() => route.path, (to, from) => {
  const a = navIndex(from || ''), b = navIndex(to)
  pageTransition.value = a >= 0 && b >= 0 && a !== b ? (b > a ? 'ax-slide-next' : 'ax-slide-prev') : 'ax-page'
  const el = document.querySelector('.ax-main')
  if (el) el.scrollTop = 0
})

// ---- 触摸手势（窄屏）：边缘滑动切页 + 顶部下拉刷新 ----
const isNarrow = () => window.matchMedia('(max-width: 900px)').matches
const ptrY = ref(0)
const ptrDragging = ref(false)
const ptrBusy = ref(false)
let ptr = null
let edge = null

function stepPage(delta) {
  const list = NAV.slice(0, 6) // 底栏那六项，导入页不参与滑动
  const i = list.findIndex((n) => route.path.startsWith(n.to))
  if (i < 0) return null
  return list[i + delta] || null
}

function onTouchStart(e) {
  if (!isNarrow() || locked.value) return
  const t = e.changedTouches[0]
  ptr = null
  edge = null
  if (mainEl.value && mainEl.value.scrollTop <= 0) ptr = { y: t.clientY, id: t.identifier }
  if (t.clientX <= 26) edge = { x: t.clientX, y: t.clientY, id: t.identifier, dir: 1 }
  else if (t.clientX >= window.innerWidth - 26) edge = { x: t.clientX, y: t.clientY, id: t.identifier, dir: -1 }
}

function onTouchMove(e) {
  for (const t of e.changedTouches) {
    if (ptr && t.identifier === ptr.id) {
      const dy = t.clientY - ptr.y
      if (dy > 0 && mainEl.value && mainEl.value.scrollTop <= 0) {
        ptrDragging.value = true
        ptrY.value = Math.min(dy * 0.45, 64)
      } else {
        ptrDragging.value = false
        ptrY.value = 0
        ptr = null
      }
    }
    if (edge && t.identifier === edge.id) {
      const dx = t.clientX - edge.x
      const dy = t.clientY - edge.y
      // 纵向分量明显更大：用户其实在滚动页面，放弃这次滑动
      if (Math.abs(dy) > Math.abs(dx) * 1.2 && Math.abs(dy) > 24) edge = null
      else if (Math.abs(dx) > 72 && Math.sign(dx) === edge.dir) {
        const target = stepPage(edge.dir === 1 ? -1 : 1) // 左缘右滑=上一页，右缘左滑=下一页
        edge = null
        if (target) router.push(target.to)
      }
    }
  }
}

function onTouchEnd() {
  if (ptr) {
    if (ptrY.value > 44 && !ptrBusy.value) doRefresh()
    ptr = null
  }
  ptrDragging.value = false
  ptrY.value = 0
  edge = null
}

async function doRefresh() {
  ptrBusy.value = true
  await runRefresh()
  setTimeout(() => { ptrBusy.value = false }, 450)
}

// 向下滚动时把右下角风格按钮收起来，别挡住内容；向上滚再出来
const fabHidden = ref(false)
let lastTop = 0
function onScroll() {
  const top = mainEl.value?.scrollTop || 0
  fabHidden.value = top > lastTop + 4 && top > 64
  lastTop = top
}

onMounted(async () => {
  window.__handleAndroidBack = () => handleAndroidBack(router)
  window.addEventListener('keydown', onKey)
  window.addEventListener('va-unauthorized', onUnauthorized)
  window.addEventListener('va-open-identity', onOpenIdentity)
  mainEl.value?.addEventListener('touchstart', onTouchStart, { passive: true })
  mainEl.value?.addEventListener('touchmove', onTouchMove, { passive: true })
  mainEl.value?.addEventListener('touchend', onTouchEnd, { passive: true })
  mainEl.value?.addEventListener('touchcancel', onTouchEnd, { passive: true })
  mainEl.value?.addEventListener('scroll', onScroll, { passive: true })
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
  delete window.__handleAndroidBack
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('va-unauthorized', onUnauthorized)
  window.removeEventListener('va-open-identity', onOpenIdentity)
  mainEl.value?.removeEventListener('touchstart', onTouchStart)
  mainEl.value?.removeEventListener('touchmove', onTouchMove)
  mainEl.value?.removeEventListener('touchend', onTouchEnd)
  mainEl.value?.removeEventListener('touchcancel', onTouchEnd)
  mainEl.value?.removeEventListener('scroll', onScroll)
})

const ptrStyle = computed(() => ({
  transform: `translate(-50%, ${ptrBusy.value ? 0 : ptrY.value - 60}px)`,
}))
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
  <div v-else class="ax-root" :class="skinClass" :style="skinVars">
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
        <button type="button" class="ax-nav-item" @click="cmdOpen = true">
          <Icon name="search" /><span>命令</span><em>Ctrl K</em>
        </button>
        <button type="button" class="ax-nav-item" @click="styleOpen = true">
          <Icon name="palette" /><span>风格</span><em>{{ activeSkin.name }}</em>
        </button>
        <span class="ax-rail-ver">V1 · 本地版</span>
      </div>
    </aside>

    <div ref="mainEl" class="ax-main">
      <SyncBanner />
      <!-- 下拉刷新指示：下拉时跟手，松手触发后转圈 -->
      <div class="ax-ptr" :class="{ 'is-busy': ptrBusy, 'is-drag': ptrDragging }" :style="ptrStyle" aria-hidden="true">
        <Icon name="refresh" :size="16" />
      </div>
      <main class="ax-content">
        <RouterView v-slot="{ Component, route: r }">
          <Transition :name="pageTransition" mode="out-in">
            <component :is="Component" :key="r.path" />
          </Transition>
        </RouterView>
      </main>
    </div>

    <nav class="ax-tabbar" aria-label="页面">
      <RouterLink v-for="item in NAV.slice(0, 6)" :key="item.to" :to="item.to" class="ax-tab" active-class="is-on">
        <Icon :name="item.icon" :size="20" />
        <span>{{ item.label }}</span>
      </RouterLink>
    </nav>

    <!-- 窄屏没有侧栏，风格面板从这里进 -->
    <button type="button" class="ax-fab" :class="{ 'is-hidden': fabHidden }" aria-label="外观风格" @click="styleOpen = true">
      <Icon name="palette" :size="22" />
    </button>

    <StyleSheet :open="styleOpen" @close="styleOpen = false" />
    <CommandPalette :open="cmdOpen" @close="cmdOpen = false" />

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
    <ConfirmHost />
    <LightboxHost />
  </div>
</template>

<style scoped>
.ax-lock { display: flex; align-items: center; justify-content: center; padding: 24px; min-height: 100vh; }
.ax-lock-card { width: min(360px, 100%); background: var(--ax-surface, #fff); border: var(--line); border-radius: var(--ax-radius); padding: 26px 22px; text-align: center; box-shadow: var(--ax-shadow-pop); animation: ax-rise var(--ax-dur-slow) var(--ax-ease-out) both; }
.ax-lock-mark { width: 54px; height: 54px; margin: 0 auto 12px; display: grid; place-items: center; border-radius: 16px; background: var(--ax-accent); color: var(--ax-accent-fg, #fff); font-size: 22px; font-weight: 700; }
.ax-lock-title { margin: 0 0 4px; font-size: 20px; font-family: var(--ax-font-display); }
.ax-lock-sub { margin: 0 0 16px; color: var(--ax-muted); font-size: 13px; }
.ax-lock-form { display: flex; gap: 8px; }
.ax-lock-form input { flex: 1; min-width: 0; }
.ax-lock-err { margin: 10px 0 0; color: var(--ax-danger); font-size: 13px; }
</style>
