<script setup>
import Icon from './Icon.vue'
import Sheet from './Sheet.vue'
import { skins, findSkin } from '../styles/skins/registry'
import { activeSkin, setSkin, setDensity } from '../styles/skins/state'
import { ui } from '../stores/ui'

defineProps({ open: Boolean })
const emit = defineEmits(['close'])
</script>

<template>
  <Sheet :open="open" title="外观风格" side="right" @close="emit('close')">
    <div class="style-panel">
      <p class="ax-sub">换风格只改变量与字体，不动布局。选一套顺眼的。</p>
      <div class="style-grid">
        <button
          v-for="s in skins"
          :key="s.id"
          type="button"
          class="style-tile"
          :class="{ 'is-on': activeSkin.id === s.id }"
          @click="setSkin(s.id)"
        >
          <span class="style-swatch">
            <i v-for="(c, i) in s.swatch" :key="i" :style="{ background: c }" />
          </span>
          <span class="style-name">{{ s.name }} <em>{{ s.no }}</em></span>
          <span class="style-sum">{{ s.summary }}</span>
        </button>
      </div>

      <div class="density-row">
        <span class="ax-label">间距密度</span>
        <div class="seg">
          <button type="button" :class="{ on: ui.density === 'cozy' }" @click="setDensity('cozy')">舒适</button>
          <button type="button" :class="{ on: ui.density === 'compact' }" @click="setDensity('compact')">紧凑</button>
        </div>
      </div>
    </div>
  </Sheet>
</template>
