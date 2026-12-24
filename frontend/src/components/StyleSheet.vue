<script setup>
import Icon from './Icon.vue'
import Sheet from './Sheet.vue'
import { skins } from '../styles/skins/registry'
import { activeSkin, setSkin, setDensity, setMotion } from '../styles/skins/state'
import { ui } from '../stores/ui'

defineProps({ open: Boolean })
const emit = defineEmits(['close'])
</script>

<template>
  <Sheet :open="open" title="外观风格" side="right" wide @close="emit('close')">
    <div class="ax-style-now">
      <h3>{{ activeSkin.name }}</h3>
      <p class="ax-sub">{{ activeSkin.summary }}</p>
    </div>

    <div class="ax-skins">
      <button
        v-for="s in skins"
        :key="s.id"
        type="button"
        class="ax-skin-tile"
        :class="{ 'is-on': activeSkin.id === s.id }"
        :aria-pressed="activeSkin.id === s.id"
        @click="setSkin(s.id)"
      >
        <span class="ax-skin-ring">
          <!-- 每块预览都套上该皮肤自己的变量，所以缩略图就是真实效果 -->
          <span class="ax-skin-frame" :style="s.vars">
            <span class="ax-skin-rail" />
            <span class="ax-skin-main">
              <i class="ax-skin-title" />
              <span class="ax-skin-card"><i /><i /></span>
              <span class="ax-skin-row"><i class="ax-skin-chip" /><i class="ax-skin-btn" /></span>
              <span class="ax-skin-bubbles"><i class="is-self" /><i class="is-other" /></span>
            </span>
          </span>
        </span>
        <span class="ax-skin-meta">
          <b>{{ s.name }}</b>
          <span>{{ s.no }}</span>
        </span>
      </button>
    </div>

    <div class="ax-style-density">
      <span class="ax-label">间距密度</span>
      <div class="ax-seg">
        <button type="button" class="ax-seg-item" :class="{ 'is-on': ui.density === 'cozy' }" @click="setDensity('cozy')">舒适</button>
        <button type="button" class="ax-seg-item" :class="{ 'is-on': ui.density === 'compact' }" @click="setDensity('compact')">紧凑</button>
      </div>
    </div>

    <div class="ax-style-density">
      <span class="ax-label">动效</span>
      <div class="ax-seg">
        <button type="button" class="ax-seg-item" :class="{ 'is-on': ui.motion !== 'off' }" @click="setMotion('auto')">灵动</button>
        <button type="button" class="ax-seg-item" :class="{ 'is-on': ui.motion === 'off' }" @click="setMotion('off')">静止</button>
      </div>
    </div>

    <ul class="ax-shortcuts">
      <li><span>切换上一套 / 下一套风格</span><span class="ax-keys"><kbd class="ax-kbd">[</kbd><kbd class="ax-kbd">]</kbd></span></li>
      <li><span>打开这个面板</span><span class="ax-keys"><kbd class="ax-kbd">S</kbd></span></li>
      <li><span>命令面板</span><span class="ax-keys"><kbd class="ax-kbd">Ctrl</kbd><kbd class="ax-kbd">K</kbd></span></li>
    </ul>
  </Sheet>
</template>
