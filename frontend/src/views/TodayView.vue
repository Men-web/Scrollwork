<script setup>
/**
 * 总览页：快捷入口、真实数据计数与皮肤速览。
 */
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import { skins } from '../styles/skins/registry'
import { activeSkin, setSkin } from '../styles/skins/state'
import { api, recordsApi, ledgerApi, filesApi } from '../api/client'

const router = useRouter()

const hour = new Date().getHours()
const greet = hour < 6 ? '夜深了' : hour < 11 ? '早上好' : hour < 14 ? '中午好' : hour < 18 ? '下午好' : '晚上好'
const today = new Date().toLocaleDateString('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' })

const STATS = ref([
  { label: '日记', value: '—', unit: '篇', icon: 'diary', to: '/diary' },
  { label: '收藏', value: '—', unit: '条', icon: 'bookmark', to: '/favorites' },
  { label: '账目', value: '—', unit: '笔', icon: 'rows', to: '/ledger' },
  { label: '文件', value: '—', unit: '个', icon: 'folder', to: '/favorites?tab=files' },
])

const diaryChars = ref(null)

const QUICK = [
  { label: '写日记', icon: 'plus', to: '/diary' },
  { label: '记一笔', icon: 'wallet', to: '/ledger' },
  { label: '加收藏', icon: 'bookmark', to: '/favorites' },
  { label: '导入', icon: 'download', to: '/import' },
]

onMounted(async () => {
  // 不使用 recordsApi.list / favoritesApi.list：它们会按 limit 覆盖离线镜像，
  // 用 limit:1 会把镜像冲成只剩 1 条，导致这里的篇数/条数失真。直接读服务端总数。
  const fetches = [
    api.get('/api/favorites', { limit: 1 }),
    ledgerApi.entries({ limit: 1 }),
    filesApi.list({ limit: 1 }),
  ]
  const res = await Promise.allSettled(fetches)
  if (res[0].status === 'fulfilled' && typeof res[0].value.total === 'number') STATS.value[1].value = res[0].value.total
  if (res[1].status === 'fulfilled' && typeof res[1].value.total === 'number') STATS.value[2].value = res[1].value.total
  if (res[2].status === 'fulfilled' && typeof res[2].value.total === 'number') STATS.value[3].value = res[2].value.total
  recordsApi.stats().then((r) => {
    if (typeof r.total === 'number') STATS.value[0].value = r.total
    if (typeof r.total_chars === 'number') diaryChars.value = r.total_chars
  }).catch(() => {})
})
</script>

<template>
  <div class="ax-page ov-page">
    <div class="ax-page-head">
      <div>
        <h1 class="ax-h1">总览</h1>
        <p class="ax-sub">{{ today }}</p>
      </div>
      <div class="ax-head-actions">
        <div class="ax-head-sub">
          <button type="button" class="ax-btn" @click="router.push('/settings')">
            <Icon name="palette" :size="16" />{{ activeSkin.name }}
          </button>
        </div>
      </div>
    </div>

    <!-- 问候 + 快捷入口 -->
    <section class="ov-hero">
      <div class="ov-hero-text">
        <span class="ax-label">SCROLLWORK</span>
        <h2 class="ov-greet">{{ greet }}</h2>
        <p class="ax-sub">今天想先记点什么？点下面的入口直接开始。</p>
      </div>
      <div class="ov-quick">
        <button v-for="q in QUICK" :key="q.label" type="button" class="ov-quick-btn" @click="router.push(q.to)">
          <Icon :name="q.icon" :size="18" />
          <span>{{ q.label }}</span>
        </button>
      </div>
    </section>

    <!-- 四张统计卡 -->
    <section class="ov-stats">
      <button v-for="s in STATS" :key="s.label" type="button" class="card ov-stat" @click="router.push(s.to)">
        <span class="ov-stat-ico"><Icon :name="s.icon" :size="18" /></span>
        <span class="ax-label">{{ s.label }}</span>
        <b class="ov-stat-num">{{ s.value }}<small>{{ s.unit }}</small></b>
      </button>
    </section>
    <p v-if="diaryChars !== null" class="ov-wordcount">所有日记累计 <b>{{ diaryChars.toLocaleString('zh-CN') }}</b> 字</p>

    <!-- 皮肤速览：点一下就换风格 -->
    <section class="panel ov-panel">
      <h2>风格速览</h2>
      <p class="ax-sub">整套界面只换 CSS 变量，布局与功能不动。当前：{{ activeSkin.name }}</p>
      <div class="ov-skins">
        <button
          v-for="s in skins"
          :key="s.id"
          type="button"
          class="ov-skin"
          :class="{ 'is-on': activeSkin.id === s.id }"
          @click="setSkin(s.id)"
        >
          <span class="ov-skin-swatch">
            <i v-for="(c, i) in s.swatch" :key="i" :style="{ background: c }" />
          </span>
          <b>{{ s.name }}</b>
          <small>{{ s.en }}</small>
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.ov-page { display: grid; gap: var(--gap); }

.ov-note {
  display: flex; align-items: center; gap: 8px;
  padding: 9px 12px;
  border: var(--line); border-radius: var(--ax-radius-sm);
  background: var(--ax-accent-soft); color: var(--ax-accent);
  font-size: 12.5px; line-height: 1.5;
}
.ov-note span { flex: 1; }

.ov-hero {
  display: grid; gap: 16px;
  padding: calc(var(--pad) * 1.3);
  border: var(--line); border-radius: var(--ax-radius);
  background: linear-gradient(135deg, color-mix(in srgb, var(--ax-accent) 12%, var(--ax-surface)), var(--ax-surface) 62%);
  box-shadow: var(--ax-shadow);
}
.ov-hero-text { display: grid; gap: 4px; }
.ov-greet {
  margin: 2px 0 0;
  font-family: var(--ax-font-display);
  font-size: calc(30px * var(--ax-title-scale));
  font-weight: var(--ax-title-w);
  letter-spacing: var(--ax-title-track);
  line-height: 1.15;
}
.ov-quick { display: flex; flex-wrap: wrap; gap: 8px; }
.ov-quick-btn {
  display: inline-flex; align-items: center; gap: 7px;
  padding: 9px 14px;
  border: var(--line-strong); border-radius: var(--ax-radius-sm);
  background: var(--ax-raised); color: var(--ax-fg);
  font: inherit; font-weight: var(--ax-btn-w); cursor: pointer;
  box-shadow: var(--ax-btn-shadow);
  transition: transform var(--ax-dur) var(--ax-ease), border-color var(--ax-dur) var(--ax-ease),
    box-shadow var(--ax-dur) var(--ax-ease), color var(--ax-dur) var(--ax-ease);
}
.ov-quick-btn:hover { border-color: var(--ax-accent); color: var(--ax-accent); box-shadow: var(--ax-btn-shadow-hover); transform: translateY(-1px); }
.ov-quick-btn:active { transform: var(--ax-press); }

.ov-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: var(--gap); }
.ov-stat { justify-items: start; text-align: left; cursor: pointer; font: inherit; color: inherit; }
.ov-stat-ico {
  display: grid; place-items: center;
  width: 34px; height: 34px;
  border-radius: var(--ax-radius-sm);
  background: var(--ax-accent-soft); color: var(--ax-accent);
}
.ov-stat-num { font-family: var(--ax-font-mono); font-size: 26px; line-height: 1.1; }
.ov-stat-num small { margin-left: 3px; font-family: var(--ax-font-body); font-size: 12px; color: var(--ax-faint); font-weight: 500; }
.ov-wordcount { margin: calc(var(--gap) * -0.5) 0 0; font-size: 12.5px; color: var(--ax-muted); }
.ov-wordcount b { font-family: var(--ax-font-mono); color: var(--ax-fg); }

.ov-cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(300px, 100%), 1fr)); gap: var(--gap); }
.ov-panel { align-content: start; }

.ov-bars { display: grid; grid-template-columns: repeat(7, 1fr); gap: 8px; height: 150px; padding-top: 6px; }
.ov-bar {
  display: flex; flex-direction: column; align-items: center; gap: 6px;
  height: 100%;
  border: 0; background: none; padding: 0; cursor: pointer; color: var(--ax-faint); font: inherit;
}
.ov-bar-track {
  flex: 1;
  display: flex; align-items: flex-end;
  width: 100%; max-width: 26px;
  border-radius: var(--ax-radius-sm);
  background: var(--ax-sunken);
  overflow: hidden;
}
.ov-bar-track i {
  display: block; width: 100%;
  background: var(--ax-line-strong);
  border-radius: var(--ax-radius-sm);
  transition: height var(--ax-dur-slow) var(--ax-spring), background-color var(--ax-dur) var(--ax-ease);
}
.ov-bar.is-on .ov-bar-track i { background: var(--ax-accent); }
.ov-bar small { font-size: 11.5px; }
.ov-bar.is-on small { color: var(--ax-accent); font-weight: 600; }
.ov-bar-tip { margin: 0; font-size: 12.5px; color: var(--ax-muted); }
.ov-bar-tip b { font-family: var(--ax-font-mono); color: var(--ax-fg); }

.ov-timeline { display: grid; gap: 2px; margin: 0; padding: 0; list-style: none; }
.ov-timeline li {
  position: relative;
  display: grid; grid-template-columns: 46px 16px minmax(0, 1fr); align-items: start; gap: 8px;
  padding: 7px 0;
}
.ov-tl-time { padding-top: 2px; }
.ov-tl-dot { position: relative; width: 8px; height: 8px; margin: 6px auto 0; border-radius: 50%; background: var(--ax-accent); }
.ov-tl-dot::after {
  content: ''; position: absolute; left: 50%; top: 10px; width: 1px; height: calc(100% + 18px);
  background: var(--ax-line); transform: translateX(-50%);
}
.ov-timeline li:last-child .ov-tl-dot::after { display: none; }
.ov-tl-body { display: grid; gap: 4px; justify-items: start; min-width: 0; }
.ov-tl-body b { font-weight: 600; font-size: 13.5px; overflow-wrap: anywhere; }

.ov-skins { display: grid; grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); gap: 8px; }
.ov-skin {
  display: grid; gap: 4px; justify-items: start;
  padding: 10px;
  border: var(--line); border-radius: var(--ax-radius-sm);
  background: var(--ax-surface); color: var(--ax-fg);
  font: inherit; text-align: left; cursor: pointer;
  transition: transform var(--ax-dur) var(--ax-ease), border-color var(--ax-dur) var(--ax-ease);
}
.ov-skin:hover { transform: translateY(-2px); border-color: var(--ax-line-strong); }
.ov-skin.is-on { border-color: var(--ax-accent); box-shadow: var(--ax-ring); }
.ov-skin-swatch { display: flex; width: 100%; height: 16px; border-radius: 5px; overflow: hidden; border: var(--line); }
.ov-skin-swatch i { flex: 1; }
.ov-skin b { font-size: 13px; }
.ov-skin small { font-family: var(--ax-font-mono); font-size: 10.5px; color: var(--ax-faint); }
</style>
