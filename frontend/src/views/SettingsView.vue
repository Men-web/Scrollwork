<script setup>
/**
 * 设置页：外观与助理身份可直接修改；手势/快捷键为使用说明。
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'
import Icon from '../components/Icon.vue'
import { skins } from '../styles/skins/registry'
import { activeSkin, setSkin, setDensity, setMotion } from '../styles/skins/state'
import { ui } from '../stores/ui'
import { settingsApi } from '../api/client'

const identity = ref({ assistant_name: 'Scrollwork', assistant_subtitle: '你的私人助理', assistant_avatar: null })

async function loadIdentity() {
  try {
    const cfg = await settingsApi.agentConfig()
    identity.value = {
      assistant_name: cfg.assistant_name || 'Scrollwork',
      assistant_subtitle: cfg.assistant_subtitle || '你的私人助理',
      assistant_avatar: cfg.assistant_avatar || null,
    }
  } catch { /* 后端未连：显示默认值 */ }
}

onMounted(() => {
  loadIdentity()
  window.addEventListener('va-identity-saved', loadIdentity)
})
onBeforeUnmount(() => window.removeEventListener('va-identity-saved', loadIdentity))

// 复用外壳里那张"编辑助理信息"抽屉
function editIdentity() {
  window.dispatchEvent(new CustomEvent('va-open-identity'))
}

const GESTURES = [
  { icon: 'right', title: '边缘滑动切页', desc: '窄屏从左缘右滑回上一页，从右缘左滑去下一页' },
  { icon: 'down', title: '下拉刷新', desc: '在页面顶部继续往下拉，松手重新拉数据' },
  { icon: 'grip', title: '抽屉下拉关闭', desc: '手机上抓住弹窗标题栏往下拖，松手即关' },
  { icon: 'up', title: '提示上滑关闭', desc: '提示条向上或向右甩出去就关掉' },
  { icon: 'eye', title: '大图双击放大', desc: '看大图时双击放大，多图左右滑切换、下拉关闭' },
]

const KEYS = [
  { keys: ['S'], text: '打开风格面板' },
  { keys: ['[', ']'], text: '上一套 / 下一套风格' },
  { keys: ['1', '…', '7'], text: '直达对应页面' },
  { keys: ['Ctrl', 'K'], text: '命令面板' },
  { keys: ['/'], text: '命令面板（搜索）' },
]
</script>

<template>
  <div class="ax-page st-page">
    <div class="ax-page-head">
      <div>
        <h1 class="ax-h1">设置</h1>
        <p class="ax-sub">外观与助理身份可以直接改</p>
      </div>
    </div>

    <div class="settings-grid">
      <!-- 外观：真实可用 -->
      <section class="panel">
        <h2>外观</h2>
        <p class="ax-sub">整套界面只换 CSS 变量，布局与功能不动。当前：{{ activeSkin.name }}</p>

        <div class="st-skins">
          <button
            v-for="s in skins"
            :key="s.id"
            type="button"
            class="ax-skin-tile"
            :class="{ 'is-on': activeSkin.id === s.id }"
            @click="setSkin(s.id)"
          >
            <span class="ax-skin-ring">
              <span class="ax-skin-frame" :style="s.vars">
                <span class="ax-skin-rail" />
                <span class="ax-skin-main">
                  <i class="ax-skin-title" />
                  <span class="ax-skin-card"><i /><i /></span>
                  <span class="ax-skin-row"><i class="ax-skin-chip" /><i class="ax-skin-btn" /></span>
                </span>
              </span>
            </span>
            <span class="ax-skin-meta"><b>{{ s.name }}</b><span>{{ s.no }}</span></span>
          </button>
        </div>

        <div class="seg-row">
          <span class="label">间距密度<small>紧凑会让卡片和行距整体收窄</small></span>
          <div class="ax-seg">
            <button type="button" class="ax-seg-item" :class="{ 'is-on': ui.density === 'cozy' }" @click="setDensity('cozy')">舒适</button>
            <button type="button" class="ax-seg-item" :class="{ 'is-on': ui.density === 'compact' }" @click="setDensity('compact')">紧凑</button>
          </div>
        </div>

        <div class="seg-row">
          <span class="label">动效<small>关掉后所有过渡与入场动画立即生效</small></span>
          <div class="ax-seg">
            <button type="button" class="ax-seg-item" :class="{ 'is-on': ui.motion !== 'off' }" @click="setMotion('auto')">灵动</button>
            <button type="button" class="ax-seg-item" :class="{ 'is-on': ui.motion === 'off' }" @click="setMotion('off')">静止</button>
          </div>
        </div>
      </section>

      <!-- 助理身份：真实数据 -->
      <section class="panel">
        <h2>助理身份</h2>
        <p class="ax-sub">存在后端，刷新不丢。</p>
        <div class="st-identity">
          <span class="ax-brand-mark st-avatar">
            <img v-if="identity.assistant_avatar" :src="identity.assistant_avatar" alt="头像" class="ax-brand-avatar" />
            <template v-else>声</template>
          </span>
          <div class="st-identity-text">
            <b>{{ identity.assistant_name }}</b>
            <small>{{ identity.assistant_subtitle }}</small>
          </div>
          <button type="button" class="ax-btn is-sm" @click="editIdentity"><Icon name="edit" :size="14" />编辑</button>
        </div>
      </section>

      <!-- 手势说明 -->
      <section class="panel">
        <h2>手势</h2>
        <p class="ax-sub">窄屏与触屏上可用。</p>
        <ul class="st-list">
          <li v-for="g in GESTURES" :key="g.title">
            <span class="st-ico"><Icon :name="g.icon" :size="16" /></span>
            <span>
              <b>{{ g.title }}</b>
              <small>{{ g.desc }}</small>
            </span>
          </li>
        </ul>
      </section>

      <!-- 快捷键 -->
      <section class="panel">
        <h2>快捷键</h2>
        <p class="ax-sub">键盘上直接按，不用先点哪里。</p>
        <ul class="ax-shortcuts">
          <li v-for="k in KEYS" :key="k.text">
            <span>{{ k.text }}</span>
            <span class="ax-keys"><kbd v-for="key in k.keys" :key="key" class="ax-kbd">{{ key }}</kbd></span>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>

<style scoped>
.st-page { display: grid; gap: var(--gap); }
.st-skins { display: grid; grid-template-columns: repeat(auto-fill, minmax(112px, 1fr)); gap: 10px; }

.st-identity { display: flex; align-items: center; gap: 12px; }
.st-avatar { width: 46px; height: 46px; font-size: 19px; flex: none; }
.st-identity-text { flex: 1; min-width: 0; display: grid; gap: 2px; }
.st-identity-text b { font-family: var(--ax-font-display); font-size: 15px; }
.st-identity-text small { color: var(--ax-faint); font-size: 12px; }

.st-list { display: grid; gap: 2px; margin: 0; padding: 0; list-style: none; }
.st-list li {
  display: flex; align-items: center; gap: 10px;
  padding: 8px 0;
  border-bottom: var(--line);
}
.st-list li:last-child { border-bottom: 0; }
.st-list li > span:nth-child(2) { flex: 1; min-width: 0; display: grid; gap: 1px; }
.st-list b { font-size: 13px; font-weight: 600; }
.st-list small { color: var(--ax-faint); font-size: 11.5px; line-height: 1.45; }
.st-ico {
  flex: none;
  display: grid; place-items: center;
  width: 30px; height: 30px;
  border-radius: var(--ax-radius-sm);
  background: var(--ax-accent-soft); color: var(--ax-accent);
}
</style>
