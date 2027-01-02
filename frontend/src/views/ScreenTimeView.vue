<script setup>
import { computed, onMounted, ref } from 'vue'
import Icon from '../components/Icon.vue'
import { pushToast } from '../composables/toast'
import {
  isNative, isGranted, openSettings, getUsage, getWidgetRange, setWidgetRange,
  fmtDuration, sparkline,
} from '../composables/screenTime'

const native = ref(isNative())
const granted = ref(false)
const range = ref('day')
const widgetRange = ref('day')
const data = ref({ range: 'day', total_ms: 0, buckets: [], items: [] })
const loading = ref(false)

const buckets = computed(() => data.value.buckets || [])
const items = computed(() => data.value.items || [])
const maxPart = computed(() => {
  let m = 1
  for (const it of items.value) for (const v of (it.parts_ms || [])) m = Math.max(m, v || 0)
  return m
})

async function load() {
  loading.value = true
  try {
    granted.value = await isGranted()
    widgetRange.value = await getWidgetRange()
    if (granted.value) data.value = await getUsage(range.value)
  } catch (e) {
    pushToast(e?.message || '读取屏幕使用时间失败', 'error')
  } finally {
    loading.value = false
  }
}

async function switchRange(r) {
  range.value = r
  await load()
}

async function goSettings() {
  try {
    await openSettings()
    pushToast('请在系统设置中开启「使用情况访问权限」，返回后点刷新', 'success')
  } catch (e) {
    pushToast(e?.message || '无法打开设置', 'error')
  }
}

async function changeWidgetRange(r) {
  try {
    widgetRange.value = await setWidgetRange(r)
    pushToast(`桌面组件已设为${r === 'week' ? '本周' : '今日'}口径，点组件即可刷新`, 'success')
  } catch (e) {
    pushToast(e?.message || '设置失败', 'error')
  }
}

onMounted(load)
</script>

<template>
  <div class="st-page">
    <header class="ax-head">
      <div>
        <h1>屏幕使用时间</h1>
        <p class="ax-head-sub">分应用 · 分时段 · 桌面组件点一下刷新</p>
      </div>
      <div class="ax-head-actions">
        <button type="button" class="ax-btn is-sm" :disabled="loading" @click="load">
          <Icon name="refresh" :size="14" /> 刷新
        </button>
      </div>
    </header>

    <div v-if="!native" class="card st-empty">
      <Icon name="clock" :size="28" />
      <p>此功能仅在安装到手机上的 Scrollwork App 内可用。</p>
      <p class="ax-sub">需要安卓「使用情况访问权限」与桌面组件支持。</p>
    </div>

    <div v-else-if="!granted" class="card st-auth">
      <h2>先开启使用权限</h2>
      <p class="ax-sub">
        安卓不允许 App 静默读取屏幕使用时间。开启一次「使用情况访问权限」后，
        就能在这里和桌面组件里看到各 App 的分时段用时；组件点一下即刷新，不实时后台收集。
      </p>
      <button type="button" class="ax-btn is-primary" @click="goSettings">
        <Icon name="lock" :size="14" /> 去开启使用权限
      </button>
      <p class="ax-sub st-tip">若提示「系统已拒绝向此应用授予访问权限」：先到 设置 → 应用 → Scrollwork → 右上角 ⋮ →「允许受限设置」，再回来开启权限。</p>
      <p class="ax-sub st-tip">开启后回到本页点「刷新」即可。</p>
    </div>

    <template v-else>
      <div class="st-bar">
        <div class="ax-seg">
          <button type="button" class="ax-seg-item" :class="{ 'is-on': range === 'day' }" @click="switchRange('day')">今日</button>
          <button type="button" class="ax-seg-item" :class="{ 'is-on': range === 'week' }" @click="switchRange('week')">本周</button>
        </div>
        <div class="st-total">
          <small>{{ range === 'week' ? '本周合计' : '今日合计' }}</small>
          <b>{{ fmtDuration(data.total_ms) }}</b>
        </div>
      </div>

      <div class="card st-widget-cfg">
        <div>
          <b>桌面组件口径</b>
          <p class="ax-sub">添加 4×2 桌面组件后，显示用时最多的 3 个 App；点组件任意处即刷新。</p>
        </div>
        <div class="ax-seg">
          <button type="button" class="ax-seg-item" :class="{ 'is-on': widgetRange === 'day' }" @click="changeWidgetRange('day')">今日</button>
          <button type="button" class="ax-seg-item" :class="{ 'is-on': widgetRange === 'week' }" @click="changeWidgetRange('week')">本周</button>
        </div>
      </div>

      <div v-if="!items.length" class="card st-empty">
        <Icon name="clock" :size="26" />
        <p>{{ range === 'week' ? '本周' : '今天' }}还没有使用记录</p>
        <p class="ax-sub">权限开启后，使用其它 App 一会儿再点刷新。</p>
      </div>

      <div v-else class="st-list">
        <div class="st-legend">
          <span>应用 / 用时</span>
          <span class="st-legend-buckets">
            <em v-for="(b, i) in buckets" :key="i">{{ b }}</em>
          </span>
        </div>
        <article v-for="(it, idx) in items" :key="it.package_name || idx" class="card st-item">
          <div class="st-item-head">
            <div class="st-item-name" :title="it.package_name">
              <span class="st-rank">{{ idx + 1 }}</span>
              <b>{{ it.app_name || it.package_name }}</b>
            </div>
            <span class="st-dur">{{ fmtDuration(it.total_ms) }}</span>
          </div>
          <div class="st-bars">
            <div
              v-for="(v, i) in (it.parts_ms || [])"
              :key="i"
              class="st-bar-cell"
              :title="`${buckets[i] || ''} ${fmtDuration(v)}`"
            >
              <div class="st-bar-track">
                <div class="st-bar-fill" :style="{ width: Math.max(0, Math.min(100, (v || 0) / maxPart * 100)) + '%' }" />
              </div>
              <small>{{ fmtDuration(v) }}</small>
            </div>
          </div>
          <div class="st-spark">{{ sparkline(it.parts_ms || []) }}</div>
        </article>
      </div>
    </template>
  </div>
</template>

<style scoped>
.st-page { display: grid; gap: 14px; }
.st-bar { display: flex; align-items: center; gap: 12px; }
.st-bar .ax-seg { flex: 1; }
.st-total { display: flex; flex-direction: column; align-items: flex-end; }
.st-total small { font-size: 11px; color: var(--ax-muted); }
.st-total b { font-size: 22px; color: var(--ax-accent); line-height: 1.2; }
.st-widget-cfg { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.st-widget-cfg > div:first-child { flex: 1; min-width: 180px; }
.st-widget-cfg p { margin: 4px 0 0; }
.st-auth, .st-empty { display: grid; justify-items: start; gap: 10px; }
.st-auth h2 { margin: 0; font-size: 16px; }
.st-auth p { margin: 0; line-height: 1.7; }
.st-tip { font-size: 12px; }
.st-list { display: grid; gap: 10px; }
.st-legend {
  display: flex; justify-content: space-between; gap: 8px;
  font-size: 11px; color: var(--ax-muted); padding: 0 4px;
}
.st-legend-buckets { display: flex; gap: 8px; }
.st-legend-buckets em { font-style: normal; }
.st-item { display: grid; gap: 8px; }
.st-item-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.st-item-name { display: flex; align-items: center; gap: 8px; min-width: 0; }
.st-item-name b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 14px; }
.st-rank {
  display: inline-grid; place-items: center; width: 20px; height: 20px; flex: none;
  border-radius: 50%; background: var(--ax-accent-soft); color: var(--ax-accent);
  font-size: 11px; font-weight: 700;
}
.st-dur { flex: none; font-size: 13px; font-weight: 600; color: var(--ax-accent); }
.st-bars { display: grid; grid-template-columns: repeat(auto-fit, minmax(48px, 1fr)); gap: 6px; }
.st-bar-cell { display: grid; gap: 3px; min-width: 0; }
.st-bar-track { height: 6px; border-radius: 99px; background: var(--ax-sunken, #ececec); overflow: hidden; }
.st-bar-fill { height: 100%; border-radius: 99px; background: var(--ax-accent); }
.st-bar-cell small { font-size: 10px; color: var(--ax-muted); text-align: center; }
.st-spark { font-family: var(--ax-font-mono, monospace); font-size: 13px; color: var(--ax-accent); letter-spacing: 1px; }
</style>
