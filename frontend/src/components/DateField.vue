<script setup>
// 自绘日期框：点开是月历浮层，不拉起浏览器全屏日期选择器。
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import Popover from './Popover.vue'
import CalGrid from './CalGrid.vue'

const props = defineProps({
  modelValue: { type: String, default: '' },
  disableFuture: { type: Boolean, default: false },
  placeholder: { type: String, default: '选择日期' },
  ariaLabel: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'change'])

const open = ref(false)
const trigger = ref(null)

const WEEKDAY_FULL = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
const label = computed(() => {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(props.modelValue || '')) return ''
  const d = new Date(props.modelValue + 'T00:00:00')
  return `${props.modelValue} · ${WEEKDAY_FULL[d.getDay()]}`
})

function pick(day) {
  emit('update:modelValue', day)
  emit('change', day)
  open.value = false
  trigger.value?.focus()
}
</script>

<template>
  <button
    ref="trigger"
    type="button"
    class="ax-select"
    :class="{ 'is-open': open, 'is-empty': !label }"
    :aria-label="ariaLabel || placeholder"
    aria-haspopup="dialog"
    :aria-expanded="open"
    @click="open = !open"
  >
    <Icon name="today" :size="15" class="ax-select-lead" />
    <span class="ax-select-val">{{ label || placeholder }}</span>
  </button>

  <Popover :open="open" :anchor="trigger" :min-width="288" :max-height="460" @close="open = false">
    <CalGrid :value="modelValue" :disable-future="disableFuture" @pick="pick" />
  </Popover>
</template>
