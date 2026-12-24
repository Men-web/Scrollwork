<script setup>
// 自绘下拉：外观跟随皮肤，弹层锚定在触发按钮旁边（不接管全屏）。
// options: [{ value, label, hint? }]
import { computed, nextTick, ref } from 'vue'
import Icon from './Icon.vue'
import Popover from './Popover.vue'

const props = defineProps({
  modelValue: { type: [String, Number], default: '' },
  options: { type: Array, default: () => [] },
  placeholder: { type: String, default: '请选择' },
  size: { type: String, default: 'md' }, // md | sm
  ariaLabel: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'change'])

const open = ref(false)
const trigger = ref(null)
const list = ref(null)
const active = ref(-1)

const current = computed(() => props.options.find((o) => o.value === props.modelValue) || null)

async function openList() {
  if (open.value) return
  active.value = props.options.findIndex((o) => o.value === props.modelValue)
  open.value = true
  await nextTick()
  list.value?.querySelector('.is-active')?.scrollIntoView({ block: 'nearest' })
}

function closeList(refocus = false) {
  if (!open.value) return
  open.value = false
  if (refocus) trigger.value?.focus()
}

function choose(o) {
  emit('update:modelValue', o.value)
  emit('change', o.value)
  closeList(true)
}

function move(step) {
  if (!props.options.length) return
  const n = props.options.length
  active.value = (Math.max(0, active.value) + step + n) % n
  nextTick(() => list.value?.querySelector('.is-active')?.scrollIntoView({ block: 'nearest' }))
}

function onTriggerKey(e) {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    if (!open.value) return openList()
    move(e.key === 'ArrowDown' ? 1 : -1)
  } else if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault()
    if (!open.value) return openList()
    if (props.options[active.value]) choose(props.options[active.value])
  }
}
</script>

<template>
  <button
    ref="trigger"
    type="button"
    class="ax-select"
    :class="[`is-${size}`, { 'is-open': open, 'is-empty': !current }]"
    :aria-label="ariaLabel || placeholder"
    aria-haspopup="listbox"
    :aria-expanded="open"
    @click="open ? closeList() : openList()"
    @keydown="onTriggerKey"
  >
    <span class="ax-select-val">{{ current ? current.label : placeholder }}</span>
    <Icon name="down" :size="14" class="ax-select-caret" />
  </button>

  <Popover :open="open" :anchor="trigger" @close="closeList(true)">
    <ul ref="list" class="ax-select-list" role="listbox">
      <li v-for="(o, i) in options" :key="String(o.value)">
        <button
          type="button"
          class="ax-select-opt"
          :class="{ 'is-on': o.value === modelValue, 'is-active': i === active }"
          role="option"
          :aria-selected="o.value === modelValue"
          @click="choose(o)"
          @pointerenter="active = i"
        >
          <span class="ax-select-opt-main">{{ o.label }}</span>
          <span v-if="o.hint" class="ax-select-opt-hint">{{ o.hint }}</span>
          <Icon v-if="o.value === modelValue" name="check" :size="14" />
        </button>
      </li>
      <li v-if="!options.length" class="ax-select-none">暂无可选项</li>
    </ul>
  </Popover>
</template>
