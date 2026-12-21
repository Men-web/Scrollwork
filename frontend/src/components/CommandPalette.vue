<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Icon from './Icon.vue'
import { skins } from '../styles/skins/registry'
import { setSkin, skinClass, skinVars } from '../styles/skins/state'

const props = defineProps({ open: Boolean })
const emit = defineEmits(['close'])
const router = useRouter()
const q = ref('')
const input = ref(null)

const NAV = [
  { label: '今日', icon: 'today', to: '/today' },
  { label: '日记', icon: 'diary', to: '/diary' },
  { label: '收藏', icon: 'bookmark', to: '/favorites' },
  { label: '文件', icon: 'folder', to: '/files' },
  { label: '账本', icon: 'rows', to: '/ledger' },
  { label: '聊天', icon: 'chat', to: '/chat' },
  { label: '设置', icon: 'palette', to: '/settings' },
]

const items = computed(() => {
  const base = NAV.map((n) => ({ ...n, kind: '页面' }))
  const skinItems = skins.map((s) => ({ label: `风格：${s.name}`, icon: 'palette', kind: '外观', skin: s.id }))
  const all = [...base, ...skinItems]
  const kw = q.value.trim().toLowerCase()
  return kw ? all.filter((x) => x.label.toLowerCase().includes(kw)) : base
})

watch(() => props.open, async (v) => {
  if (v) {
    q.value = ''
    await nextTick()
    input.value?.focus()
  }
})

function run(item) {
  if (item.skin) setSkin(item.skin)
  else router.push(item.to)
  emit('close')
}
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="ax-portal" :class="skinClass" :style="skinVars">
      <div class="ax-palette-mask" @click="emit('close')" />
      <div class="ax-palette" role="dialog" aria-label="命令面板">
        <div class="ax-palette-input">
          <Icon name="search" />
          <input ref="input" v-model="q" placeholder="搜索页面、切换风格…" @keydown.esc="emit('close')" @keydown.enter="items[0] && run(items[0])" />
          <kbd class="ax-kbd">ESC</kbd>
        </div>
        <ul class="ax-palette-list">
          <li v-for="item in items" :key="item.label + item.kind">
            <button type="button" @click="run(item)">
              <Icon :name="item.icon" />
              <span>{{ item.label }}</span>
              <em>{{ item.kind }}</em>
            </button>
          </li>
          <li v-if="!items.length" class="ax-palette-empty">没有匹配项</li>
        </ul>
      </div>
    </div>
  </Teleport>
</template>
