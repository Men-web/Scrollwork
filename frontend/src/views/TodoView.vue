<script setup>
import { computed, onMounted, ref } from 'vue'
import Icon from '../components/Icon.vue'
import EmptyState from '../components/EmptyState.vue'
import Sheet from '../components/Sheet.vue'
import DateField from '../components/DateField.vue'
import { todosApi } from '../api/client'
import { pushToast, notifyError } from '../composables/toast'
import { confirmDialog } from '../composables/confirm'
import { useRefresh } from '../composables/refresh'

const items = ref([])
const loading = ref(false)
const saving = ref(false)
const statusFilter = ref('active')
const viewMode = ref('timeline')
const categoryFilter = ref('')
const q = ref('')

const sheetOpen = ref(false)
const editing = ref(null)
const formErr = ref('')
const form = ref(blankForm())
const newCat = ref('')
const addingCat = ref(false)

const PRIORITIES = [
  { v: 'low', label: '低' },
  { v: 'medium', label: '中' },
  { v: 'high', label: '高' },
]
const PRIORITY_LABEL = { low: '低', medium: '中', high: '高' }

function today() { return new Date().toISOString().slice(0, 10) }
function blankForm() {
  return { title: '', note: '', due_day: '', priority: 'medium', category: '', done: false }
}

const categories = computed(() => {
  const s = new Set()
  for (const t of items.value) if (t.category) s.add(t.category)
  return [...s].sort((a, b) => a.localeCompare(b, 'zh'))
})
const categoryChips = computed(() => [...new Set([...categories.value, ...(form.value.category ? [form.value.category] : [])])])
const incompleteCount = computed(() => items.value.filter((t) => !t.done).length)
const doneCount = computed(() => items.value.filter((t) => t.done).length)

const visible = computed(() => {
  let list = items.value
  if (statusFilter.value === 'active') list = list.filter((t) => !t.done)
  else if (statusFilter.value === 'done') list = list.filter((t) => !!t.done)
  if (categoryFilter.value) list = list.filter((t) => t.category === categoryFilter.value)
  const kw = String(q.value || '').trim()
  if (kw) {
    const words = kw.toLowerCase().split(/\s+/).filter(Boolean)
    list = list.filter((t) => {
      const hay = ((t.title || '') + '\n' + (t.note || '')).toLowerCase()
      return words.every((w) => hay.includes(w))
    })
  }
  return list
})

function dateLabel(day) {
  const t = today()
  if (day === t) return '今天'
  const [y, m, d] = day.split('-').map(Number)
  const dt = new Date(y, m - 1, d)
  const [ty, tm, td] = t.split('-').map(Number)
  const diff = Math.round((dt - new Date(ty, tm - 1, td)) / 86400000)
  if (diff === 1) return '明天'
  if (diff === -1) return '昨天'
  const wk = '日一二三四五六'[dt.getDay()]
  return `${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')} 周${wk}`
}

const categoryGroups = computed(() => {
  const map = new Map()
  for (const t of visible.value) {
    const name = (t.category || '').trim() || '未分类'
    if (!map.has(name)) map.set(name, [])
    map.get(name).push(t)
  }
  const prioRank = { high: 0, medium: 1, low: 2 }
  return [...map.entries()]
    .sort(([a], [b]) => (a === '未分类' ? 1 : b === '未分类' ? -1 : a.localeCompare(b, 'zh')))
    .map(([name, items]) => ({
      name,
      items: items.sort((a, b) => (prioRank[a.priority] ?? 1) - (prioRank[b.priority] ?? 1) || String(b.created_at || '').localeCompare(String(a.created_at || ''))),
    }))
})

const timelineGroups = computed(() => {
  const t = today()
  const map = new Map()
  const ensure = (key, label, tone, order) => {
    if (!map.has(key)) map.set(key, { key, label, tone, order, items: [] })
    return map.get(key)
  }
  for (const item of visible.value) {
    if (item.done) ensure('done', '已完成', 'done', 99999999).items.push(item)
    else if (item.due_day && item.due_day < t) ensure('overdue', '逾期', 'danger', 0).items.push(item)
    else if (item.due_day) ensure(item.due_day, dateLabel(item.due_day), item.due_day === t ? 'info' : '', Number(item.due_day.replace(/-/g, ''))).items.push(item)
    else ensure('undated', '未排期', '', 90000000).items.push(item)
  }
  const prioRank = { high: 0, medium: 1, low: 2 }
  const groups = [...map.values()].sort((a, b) => a.order - b.order)
  for (const g of groups) {
    if (g.key === 'done') g.items.sort((a, b) => String(b.completed_at || b.updated_at || '').localeCompare(String(a.completed_at || a.updated_at || '')))
    else g.items.sort((a, b) => (prioRank[a.priority] ?? 1) - (prioRank[b.priority] ?? 1) || String(b.created_at || '').localeCompare(String(a.created_at || '')))
  }
  return groups
})

async function load() {
  loading.value = true
  try {
    const res = await todosApi.list({ limit: 5000 })
    items.value = res?.items || []
  } catch (e) { notifyError(e) } finally { loading.value = false }
}

function openNew() {
  editing.value = null
  form.value = blankForm()
  formErr.value = ''
  addingCat.value = false
  newCat.value = ''
  sheetOpen.value = true
}

function openEdit(t) {
  editing.value = t
  form.value = {
    title: t.title || '', note: t.note || '', due_day: t.due_day || '',
    priority: t.priority || 'medium', category: t.category || '', done: !!t.done,
  }
  formErr.value = ''
  addingCat.value = false
  newCat.value = ''
  sheetOpen.value = true
}

function commitNewCat() {
  const name = newCat.value.trim()
  if (!name) return
  form.value.category = name
  newCat.value = ''
  addingCat.value = false
}

async function save() {
  if (saving.value) return
  const title = String(form.value.title || '').trim()
  if (!title) { formErr.value = '请填写代办内容'; return }
  saving.value = true
  formErr.value = ''
  const body = {
    title,
    note: String(form.value.note || '').trim() || null,
    due_day: form.value.due_day || null,
    priority: form.value.priority || 'medium',
    category: String(form.value.category || '').trim() || null,
    done: !!form.value.done,
  }
  if (!editing.value) body.created_day = today()
  try {
    if (editing.value) await todosApi.update(editing.value.id, body)
    else await todosApi.create(body)
    sheetOpen.value = false
    pushToast('已保存', 'success')
    await load()
  } catch (e) { formErr.value = e?.message || '保存失败，改动已保留在本机' } finally { saving.value = false }
}

async function toggle(t) {
  try {
    await todosApi.update(t.id, { done: !t.done })
    await load()
  } catch (e) { notifyError(e) }
}

async function remove(t) {
  const ok = await confirmDialog({ title: '删除代办', message: `确定删除「${t.title}」？删除后无法恢复。`, danger: true })
  if (!ok) return
  try {
    await todosApi.remove(t.id)
    pushToast('已删除', 'success')
    await load()
  } catch (e) { notifyError(e) }
}

function isOverdue(t) {
  return !t.done && t.due_day && t.due_day < today()
}

onMounted(load)
useRefresh(load)
</script>

<template>
  <div class="ax-page">
    <div class="ax-page-head">
      <div>
        <h1 class="ax-h1">代办</h1>
        <p class="ax-sub">未完成 {{ incompleteCount }} · 已完成 {{ doneCount }}</p>
      </div>
      <div class="ax-head-actions">
        <button type="button" class="ax-btn is-primary" @click="openNew"><Icon name="plus" />新建代办</button>
      </div>
    </div>

    <div class="todo-controls">
      <div class="ax-seg todo-seg-status">
        <button type="button" class="ax-seg-item" :class="{'is-on':statusFilter==='active'}" @click="statusFilter='active'">未完成</button>
        <button type="button" class="ax-seg-item" :class="{'is-on':statusFilter==='done'}" @click="statusFilter='done'">已完成</button>
        <button type="button" class="ax-seg-item" :class="{'is-on':statusFilter==='all'}" @click="statusFilter='all'">全部</button>
      </div>
      <div class="ax-seg todo-seg-view">
        <button type="button" class="ax-seg-item" :class="{'is-on':viewMode==='timeline'}" @click="viewMode='timeline'">时间轴</button>
        <button type="button" class="ax-seg-item" :class="{'is-on':viewMode==='category'}" @click="viewMode='category'">分类</button>
        <button type="button" class="ax-seg-item" :class="{'is-on':viewMode==='list'}" @click="viewMode='list'">列表</button>
      </div>
    </div>

    <div class="toolbar todo-search">
      <input v-model="q" placeholder="搜索代办内容" style="flex:1;min-width:120px" />
      <button v-if="q || categoryFilter" type="button" class="ax-btn" @click="q='';categoryFilter=''">清除</button>
    </div>

    <div v-if="categories.length" class="chips todo-cats">
      <button type="button" class="chip" :class="{ on: !categoryFilter }" @click="categoryFilter=''">全部</button>
      <button v-for="c in categories" :key="c" type="button" class="chip" :class="{ on: categoryFilter===c }" @click="categoryFilter = categoryFilter===c ? '' : c">{{ c }}</button>
    </div>

    <div v-if="visible.length && viewMode==='timeline'" class="tl-scroll">
      <div class="tl-track">
        <div class="tl-axis"></div>
        <div v-for="g in timelineGroups" :key="g.key" class="tl-group">
          <div class="tl-node" :class="'is-' + (g.tone || 'plain')">
            <span class="tl-dot"></span>
            <span class="tl-label">{{ g.label }} <em>{{ g.items.length }}</em></span>
          </div>
          <div class="tl-cards">
            <div v-for="t in g.items" :key="t.id" class="tl-card" :class="{ 'is-done': t.done }">
              <div class="tl-card-top">
                <button type="button" class="todo-check" :aria-label="t.done ? '标为未完成' : '标为完成'" @click="toggle(t)">
                  <Icon v-if="t.done" name="check" :size="14" />
                </button>
                <div class="tl-card-title" @click="openEdit(t)">{{ t.title }}</div>
              </div>
              <div v-if="t.note" class="tl-card-note" @click="openEdit(t)">{{ t.note }}</div>
              <div class="tl-card-foot">
                <div class="tl-card-meta" @click="openEdit(t)">
                  <span v-if="t.due_day" class="todo-due" :class="{ 'is-overdue': isOverdue(t) }">
                    <Icon name="clock" :size="11" /> {{ t.due_day.slice(5) }}{{ isOverdue(t) ? ' 逾期' : '' }}
                  </span>
                  <span v-if="t.category" class="todo-tag">{{ t.category }}</span>
                  <span class="todo-prio" :class="'is-' + (t.priority || 'medium')">{{ PRIORITY_LABEL[t.priority] || '中' }}</span>
                </div>
                <div class="tl-card-actions">
                  <button type="button" class="ax-icon-btn" aria-label="编辑" @click="openEdit(t)"><Icon name="edit" :size="13" /></button>
                  <button type="button" class="ax-icon-btn" aria-label="删除" @click="remove(t)"><Icon name="trash" :size="13" /></button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div v-else-if="visible.length && viewMode==='category'" class="todo-cat-groups">
      <section v-for="g in categoryGroups" :key="g.name" class="todo-cat-group">
        <div class="todo-cat-head"><span>{{ g.name }}</span><em>{{ g.items.length }}</em></div>
        <div class="todo-list">
          <div v-for="t in g.items" :key="t.id" class="todo-row" :class="{ 'is-done': t.done }">
            <button type="button" class="todo-check" :aria-label="t.done ? '标为未完成' : '标为完成'" @click="toggle(t)">
              <Icon v-if="t.done" name="check" :size="14" />
            </button>
            <div class="todo-body" @click="openEdit(t)">
              <div class="todo-title">{{ t.title }}</div>
              <div v-if="t.note" class="todo-note">{{ t.note }}</div>
              <div class="todo-meta">
                <span v-if="t.due_day" class="todo-due" :class="{ 'is-overdue': isOverdue(t) }">
                  <Icon name="clock" :size="12" /> {{ t.due_day }}{{ isOverdue(t) ? ' · 已逾期' : '' }}
                </span>
                <span class="todo-prio" :class="'is-' + (t.priority || 'medium')">{{ PRIORITY_LABEL[t.priority] || '中' }}</span>
              </div>
            </div>
            <div class="todo-actions">
              <button type="button" class="ax-icon-btn" aria-label="编辑" @click="openEdit(t)"><Icon name="edit" :size="15" /></button>
              <button type="button" class="ax-icon-btn" aria-label="删除" @click="remove(t)"><Icon name="trash" :size="15" /></button>
            </div>
          </div>
        </div>
      </section>
    </div>

    <div v-else-if="visible.length" class="todo-list">
      <div v-for="t in visible" :key="t.id" class="todo-row" :class="{ 'is-done': t.done }">
        <button type="button" class="todo-check" :aria-label="t.done ? '标为未完成' : '标为完成'" @click="toggle(t)">
          <Icon v-if="t.done" name="check" :size="14" />
        </button>
        <div class="todo-body" @click="openEdit(t)">
          <div class="todo-title">{{ t.title }}</div>
          <div v-if="t.note" class="todo-note">{{ t.note }}</div>
          <div class="todo-meta">
            <span v-if="t.due_day" class="todo-due" :class="{ 'is-overdue': isOverdue(t) }">
              <Icon name="clock" :size="12" /> {{ t.due_day }}{{ isOverdue(t) ? ' · 已逾期' : '' }}
            </span>
            <span v-if="t.category" class="todo-tag">{{ t.category }}</span>
            <span class="todo-prio" :class="'is-' + (t.priority || 'medium')">{{ PRIORITY_LABEL[t.priority] || '中' }}</span>
          </div>
        </div>
        <div class="todo-actions">
          <button type="button" class="ax-icon-btn" aria-label="编辑" @click="openEdit(t)"><Icon name="edit" :size="15" /></button>
          <button type="button" class="ax-icon-btn" aria-label="删除" @click="remove(t)"><Icon name="trash" :size="15" /></button>
        </div>
      </div>
    </div>

    <EmptyState v-else icon="check" :title="loading ? '加载中…' : '这里还没有代办'"
                :hint="statusFilter==='done' ? '完成一项后会出现在这里' : '点右上角新建，记录要做的事'">
      <button v-if="statusFilter==='active'" type="button" class="ax-btn is-primary" @click="openNew">新建第一条</button>
    </EmptyState>

    <Sheet :open="sheetOpen" :title="editing ? '编辑代办' : '新建代办'" @close="sheetOpen=false">
      <div class="field">
        <label>内容</label>
        <input v-model="form.title" placeholder="要做什么" @input="formErr=''" @keyup.enter="save" />
      </div>
      <div class="field"><label>说明</label><textarea v-model="form.note" rows="3" placeholder="可选，补充说明"></textarea></div>
      <div class="field-row">
        <div class="field"><label>截止日期</label><DateField v-model="form.due_day" placeholder="可选" /></div>
        <div class="field">
          <label>优先级</label>
          <div class="chips">
            <button v-for="p in PRIORITIES" :key="p.v" type="button" class="chip" :class="{on:form.priority===p.v}" @click="form.priority=p.v">{{ p.label }}</button>
          </div>
        </div>
      </div>
      <div class="field">
        <label>分类</label>
        <div class="chips">
          <button type="button" class="chip" :class="{ on: !form.category }" @click="form.category=''">无</button>
          <button v-for="c in categoryChips" :key="c" type="button" class="chip" :class="{ on: form.category===c }" @click="form.category = form.category===c ? '' : c">{{ c }}</button>
          <button type="button" class="chip" :class="{ on: addingCat }" @click="addingCat = !addingCat"><Icon name="plus" :size="12" />新分类</button>
        </div>
        <div v-if="addingCat" class="toolbar" style="margin:8px 0 0">
          <input v-model="newCat" placeholder="输入新分类名称" @keyup.enter="commitNewCat" />
          <button type="button" class="ax-btn is-primary is-sm" @click="commitNewCat">添加</button>
        </div>
      </div>
      <div class="toolbar" style="justify-content:flex-end;align-items:center">
        <span v-if="formErr" class="ax-meta" style="color:var(--ax-danger);margin-right:auto">{{ formErr }}</span>
        <button type="button" class="ax-btn" @click="sheetOpen=false">取消</button>
        <button type="button" class="ax-btn is-primary" :disabled="saving" @click="save">{{ saving ? '保存中…' : '保存' }}</button>
      </div>
    </Sheet>
  </div>
</template>

<style scoped>
.todo-controls { display: flex; gap: 8px; margin-bottom: 8px; }
.todo-controls .ax-seg { display: flex; }
.todo-seg-status { flex: 1.2; }
.todo-seg-view { flex: 1.15; }
.todo-controls .ax-seg-item { flex: 1; justify-content: center; padding: 6px 4px; font-size: 13px; }
.todo-search { margin-bottom: 8px; }
.todo-cats { margin-bottom: 12px; }

.tl-scroll {
  overflow-x: auto; overflow-y: hidden; -webkit-overflow-scrolling: touch;
  padding: 2px 0 12px; scrollbar-width: none;
}
.tl-scroll::-webkit-scrollbar { display: none; }
.tl-track { position: relative; display: inline-flex; align-items: flex-start; gap: 16px; padding: 52px 16px 2px 4px; min-width: 100%; }
.tl-axis { position: absolute; left: 0; right: 0; top: 34px; height: 2px; background: var(--ax-line-strong, #d7d9df); }
.tl-group { position: relative; display: flex; flex-direction: column; }
.tl-node { position: absolute; top: -42px; left: 0; display: flex; flex-direction: column-reverse; align-items: flex-start; gap: 3px; white-space: nowrap; }
.tl-dot { width: 11px; height: 11px; border-radius: 50%; background: var(--ax-muted); border: 2px solid var(--ax-surface, #fff); box-shadow: 0 0 0 1px var(--ax-line-strong, #d7d9df); }
.tl-label { font-size: 12px; font-weight: 600; color: var(--ax-muted); }
.tl-label em { font-style: normal; opacity: .7; font-weight: 400; }
.tl-node.is-danger .tl-dot { background: var(--ax-danger); box-shadow: 0 0 0 1px var(--ax-danger); }
.tl-node.is-danger .tl-label { color: var(--ax-danger); }
.tl-node.is-info .tl-dot { background: var(--ax-accent); box-shadow: 0 0 0 1px var(--ax-accent); }
.tl-node.is-info .tl-label { color: var(--ax-accent); }
.tl-node.is-done .tl-dot { background: var(--ax-surface, #fff); }
.tl-cards { display: flex; gap: 10px; }
.tl-card {
  width: 216px; flex: none; min-height: 126px; display: flex; flex-direction: column; gap: 6px;
  padding: 11px 12px; background: var(--ax-surface, #fff); border: var(--line);
  border-radius: var(--ax-radius); box-shadow: var(--ax-shadow, 0 1px 3px rgba(0,0,0,.04));
}
.tl-card.is-done { opacity: .65; }
.tl-card-top { display: flex; align-items: flex-start; gap: 8px; }
.tl-card-title { flex: 1; min-width: 0; font-size: 14px; font-weight: 600; line-height: 1.4; word-break: break-word; cursor: pointer; }
.tl-card.is-done .tl-card-title { text-decoration: line-through; }
.tl-card-foot { margin-top: auto; display: flex; align-items: flex-end; justify-content: space-between; gap: 2px; }
.tl-card-actions { display: flex; gap: 0; flex: none; margin: 0 -5px -5px 0; }
.tl-card-actions .ax-icon-btn { width: 24px; height: 24px; border: none; background: transparent; }
.tl-card-note { font-size: 12px; color: var(--ax-muted); white-space: pre-wrap; word-break: break-word; cursor: pointer; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.tl-card-meta { min-width: 0; display: flex; flex-wrap: wrap; gap: 4px; align-items: center; font-size: 11px; color: var(--ax-muted); cursor: pointer; }
.tl-card-meta .todo-due { font-size: 11px; }

.todo-cat-groups { display: grid; gap: 14px; }
.todo-cat-head { display: flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 600; margin-bottom: 8px; padding-left: 2px; }
.todo-cat-head em { font-style: normal; font-size: 11px; font-weight: 400; color: var(--ax-muted); background: var(--ax-sunken, #f2f3f6); padding: 1px 7px; border-radius: 999px; }
.todo-list { display: flex; flex-direction: column; gap: 8px; }
.todo-row {
  display: flex; align-items: flex-start; gap: 10px; padding: 12px 14px;
  background: var(--ax-surface, #fff); border: var(--line); border-radius: var(--ax-radius);
  box-shadow: var(--ax-shadow, 0 1px 3px rgba(0,0,0,.04));
}
.todo-row.is-done { opacity: .65; }
.todo-check {
  flex: none; width: 22px; height: 22px; margin-top: 2px; display: grid; place-items: center;
  border-radius: 7px; border: 1.5px solid var(--ax-line-strong, #d7d9df);
  background: transparent; color: var(--ax-accent-fg, #fff); cursor: pointer;
}
.todo-row.is-done .todo-check { background: var(--ax-accent); border-color: var(--ax-accent); }
.todo-body { flex: 1; min-width: 0; cursor: pointer; }
.todo-title { font-size: 15px; font-weight: 600; line-height: 1.45; word-break: break-word; }
.todo-row.is-done .todo-title { text-decoration: line-through; }
.todo-note { margin-top: 4px; font-size: 13px; color: var(--ax-muted); white-space: pre-wrap; word-break: break-word; }
.todo-meta { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 8px; font-size: 12px; color: var(--ax-muted); }
.todo-due { display: inline-flex; align-items: center; gap: 3px; }
.todo-due.is-overdue { color: var(--ax-danger); font-weight: 600; }
.todo-tag { padding: 1px 7px; border-radius: 999px; background: var(--ax-sunken, #f2f3f6); }
.todo-prio { padding: 1px 7px; border-radius: 999px; background: var(--ax-sunken, #f2f3f6); }
.todo-prio.is-high { color: var(--ax-danger); background: var(--ax-danger-soft); }
.todo-prio.is-low { color: var(--ax-muted); }
.todo-actions { display: flex; gap: 2px; flex: none; }
</style>
