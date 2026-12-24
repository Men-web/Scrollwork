<script setup>
import { ref, computed, onMounted } from 'vue'
import Icon from '../components/Icon.vue'
import EmptyState from '../components/EmptyState.vue'
import Sheet from '../components/Sheet.vue'
import Picker from '../components/Picker.vue'
import DateField from '../components/DateField.vue'
import { ledgerApi } from '../api/client'
import { pushToast, notifyError } from '../composables/toast'
import { confirmDialog } from '../composables/confirm'
import { useRefresh } from '../composables/refresh'

// 直观模型：账户(有初始余额) + 分类(自由文本) + 收支类型(kind)。
// 底层仍是多维账本：账户/分类映射为两个维度，kind 是账目显式字段。
const ACCOUNT_DIM = '账户'
const CATEGORY_DIM = '分类'

const dims = ref([])
const values = ref({})        // dimension_id -> [{id,name,initial_balance,...}]
const entries = ref([])
const balance = ref([])
const stats = ref([])
const statGroup = ref('month')
const loading = ref(false)
const formErr = ref('')

// 筛选条件：类型 / 分类 / 标签（账户等维度值）
const filterKind = ref('')
const filterCategory = ref('')
const filterTag = ref('')
const hasFilter = computed(() => !!(filterKind.value || filterCategory.value || filterTag.value))
const allTagValues = computed(() => {
  const out = []
  for (const d of dims.value) {
    for (const v of (values.value[d.id] || [])) out.push({ id: v.id, name: v.name, dimId: d.id, dimName: d.name })
  }
  return out
})
const categoryOptions = computed(() => {
  const s = new Set(categories.value.map((c) => c.name))
  for (const e of entries.value) if (e.category) s.add(e.category)
  return [...s]
})
// 下拉选项（自绘 Picker 用）
const accountOptions = computed(() => accounts.value.map((a) => ({ value: a.id, label: a.name })))
const categoryFilterOptions = computed(() => [
  { value: '', label: '全部分类' },
  ...categoryOptions.value.map((c) => ({ value: c, label: c })),
])
const tagFilterOptions = computed(() => [
  { value: '', label: '全部标签' },
  ...allTagValues.value.map((t) => ({ value: t.id, label: `${t.dimName} · ${t.name}` })),
])
const filteredEntries = computed(() => entries.value.filter((e) => {
  if (filterKind.value && (e.kind || 'expense') !== filterKind.value) return false
  if (filterCategory.value) {
    const catVal = categoryDim.value ? valueName(e.tag_values?.[categoryDim.value.id]) : ''
    if ((e.category || catVal) !== filterCategory.value) return false
  }
  if (filterTag.value) {
    const inTags = Object.values(e.tag_values || {}).includes(filterTag.value)
    const tag = allTagValues.value.find((t) => t.id === filterTag.value)
    const inCatText = tag && tag.dimId === categoryDim.value?.id && e.category === tag.name
    if (!inTags && !inCatText) return false
  }
  return true
}))

function clearFilters() {
  filterKind.value = ''
  filterCategory.value = ''
  filterTag.value = ''
}

const accounts = computed(() => values.value[accountDim.value?.id] || [])
const categories = computed(() => values.value[categoryDim.value?.id] || [])
const accountDim = computed(() => dims.value.find((d) => d.name === ACCOUNT_DIM))
const categoryDim = computed(() => dims.value.find((d) => d.name === CATEGORY_DIM))

const entryOpen = ref(false)
const editing = ref(null)
const form = ref({ kind: 'expense', amount: '', day: new Date().toISOString().slice(0, 10), accountId: '', category: '', note: '' })

// 分类用"选标签"而不是下拉：已有分类直接点，未有的现写一个
const addingCat = ref(false)
const newCat = ref('')
const extraCats = ref([])
const catChips = computed(() => [...new Set([...categoryOptions.value, ...extraCats.value])])

function commitNewCat() {
  const name = newCat.value.trim()
  if (!name) return
  if (!catChips.value.includes(name)) extraCats.value.push(name)
  form.value.category = name
  newCat.value = ''
  addingCat.value = false
}

const dictOpen = ref(false)
const dictTab = ref('account')  // account | category
const dictName = ref('')
const dictInitial = ref('')

const KINDS = [
  { v: 'expense', label: '支出' },
  { v: 'income', label: '收入' },
  { v: 'transfer', label: '转账' },
]

function valueName(id) {
  for (const list of Object.values(values.value)) {
    const v = list.find((x) => x.id === id)
    if (v) return v.name
  }
  return ''
}

function kindLabel(kind) {
  return KINDS.find((k) => k.v === kind)?.label || '支出'
}

function categoryOf(e) {
  if (e.category) return e.category
  return categoryDim.value ? valueName(e.tag_values?.[categoryDim.value.id]) : ''
}

async function load() {
  loading.value = true
  try {
    dims.value = await ledgerApi.dims()
    // 确保"账户""分类"两个维度存在（首次使用自动建，用户无感）
    for (const name of [ACCOUNT_DIM, CATEGORY_DIM]) {
      if (!dims.value.some((d) => d.name === name)) await ledgerApi.addDim(name)
    }
    dims.value = await ledgerApi.dims()
    const pairs = await Promise.all(dims.value.map(async (d) => [d.id, await ledgerApi.values(d.id)]))
    values.value = Object.fromEntries(pairs)

    if (accountDim.value) balance.value = await ledgerApi.balance(accountDim.value.id)
    // 分页拉全量，保证筛选覆盖所有账目
    let offset = 0
    let total = Infinity
    const all = []
    while (offset < total) {
      const page = await ledgerApi.entries({ limit: 200, offset })
      const batch = page.items || []
      all.push(...batch)
      total = page.total ?? all.length
      if (!batch.length) break
      offset += batch.length
    }
    entries.value = all
    await loadStats()
  } catch (e) { notifyError(e) } finally { loading.value = false }
}

async function loadStats() {
  try {
    const now = new Date()
    const to = `${now.getFullYear()}-12-31`
    const from = `${now.getFullYear()}-01-01`
    stats.value = await ledgerApi.stats({ day_from: from, day_to: to, group_by: statGroup.value })
  } catch (e) { notifyError(e) }
}

function openNew() {
  editing.value = null
  formErr.value = ''
  addingCat.value = false
  newCat.value = ''
  extraCats.value = []
  form.value = { kind: 'expense', amount: '', day: new Date().toISOString().slice(0, 10), accountId: accounts.value[0]?.id || '', category: '', note: '' }
  entryOpen.value = true
}

function openEdit(e) {
  editing.value = e
  formErr.value = ''
  addingCat.value = false
  newCat.value = ''
  extraCats.value = []
  const acctVal = accountDim.value ? e.tag_values?.[accountDim.value.id] : ''
  form.value = {
    kind: e.kind || 'expense', amount: e.amount, day: e.day,
    accountId: acctVal || '', category: e.category || '', note: e.note || '',
  }
  entryOpen.value = true
}

async function saveEntry() {
  const raw = String(form.value.amount ?? '').trim()
  const num = Number(raw)
  if (!raw || Number.isNaN(num) || num <= 0) {
    formErr.value = '请输入金额'
    pushToast('请输入金额', 'error')
    return
  }
  if (!form.value.accountId && form.value.kind !== 'transfer') {
    formErr.value = '请选择账户'
    pushToast('请选择账户', 'error')
    return
  }
  formErr.value = ''
  try {
    const tagValues = {}
    if (form.value.accountId && accountDim.value) tagValues[accountDim.value.id] = form.value.accountId
    // 分类：优先用已有维度值，否则按自由文本写一个新值
    let categoryName = (form.value.category || '').trim()
    if (categoryName && categoryDim.value) {
      let cv = categories.value.find((v) => v.name === categoryName)
      if (!cv) {
        cv = await ledgerApi.addValue({ dimension_id: categoryDim.value.id, name: categoryName })
        await load()
      }
      tagValues[categoryDim.value.id] = cv.id
    }
    const body = {
      amount: String(form.value.amount), day: form.value.day,
      note: form.value.note || null, kind: form.value.kind,
      category: categoryName || null, tag_values: tagValues,
    }
    if (editing.value) await ledgerApi.updateEntry(editing.value.id, body)
    else await ledgerApi.addEntry(body)
    pushToast('已记账', 'success')
    entryOpen.value = false
    await load()
  } catch (e) { notifyError(e) }
}

async function removeEntry(entry) {
  const id = typeof entry === 'string' ? entry : entry?.id
  if (!id) return
  const ok = await confirmDialog({ title: '删除这笔账', message: '删除后无法恢复，账户余额会同步变化。' })
  if (!ok) return
  try { await ledgerApi.removeEntry(id); await load(); pushToast('已删除', 'success') }
  catch (err) { notifyError(err) }
}

async function addAccount() {
  if (!dictName.value.trim() || !accountDim.value) return
  try {
    const body = { dimension_id: accountDim.value.id, name: dictName.value.trim() }
    if (dictInitial.value !== '') body.initial_balance = String(dictInitial.value)
    await ledgerApi.addValue(body)
    dictName.value = ''; dictInitial.value = ''
    await load()
  } catch (e) { notifyError(e) }
}

async function addCategory() {
  if (!dictName.value.trim() || !categoryDim.value) return
  try {
    await ledgerApi.addValue({ dimension_id: categoryDim.value.id, name: dictName.value.trim() })
    dictName.value = ''
    await load()
  } catch (e) { notifyError(e) }
}

async function removeValue(v) {
  const ok = await confirmDialog({
    title: `删除「${v.name}」`,
    message: '相关账目会解除关联，账目本身不会被删除。',
  })
  if (!ok) return
  try { await ledgerApi.removeValue(v.id); await load() }
  catch (e) { notifyError(e) }
}

function openDict(tab) { dictTab.value = tab; dictName.value = ''; dictInitial.value = ''; dictOpen.value = true }

onMounted(load)
useRefresh(load)
</script>

<template>
  <div class="ax-page">
    <div class="ax-page-head">
      <div>
        <h1 class="ax-h1">账本</h1>
      </div>
      <div class="ax-head-actions">
        <div class="ax-head-sub">
          <button type="button" class="ax-btn" @click="openDict('account')"><Icon name="rows" :size="16" />账户</button>
          <button type="button" class="ax-btn" @click="openDict('category')"><Icon name="rows" :size="16" />分类</button>
        </div>
        <button type="button" class="ax-btn is-primary" @click="openNew"><Icon name="plus" />记一笔</button>
      </div>
    </div>

    <div class="stat-row">
      <div v-for="b in balance" :key="b.value_id" class="stat-box">
        <span class="ax-label"><Icon name="wallet" :size="13" /> {{ b.name }}</span>
        <b>¥ {{ b.balance }}</b>
      </div>
      <div v-if="!balance.length" class="ax-hint">添加账户后可查看余额</div>
    </div>

    <div class="toolbar">
      <span class="ax-label">统计</span>
      <div class="ax-seg">
        <button type="button" class="ax-seg-item" :class="{'is-on':statGroup==='month'}" @click="statGroup='month';loadStats()">按月</button>
        <button type="button" class="ax-seg-item" :class="{'is-on':statGroup==='week'}" @click="statGroup='week';loadStats()">按周</button>
      </div>
    </div>
    <div v-if="stats.length" class="stat-row">
      <div v-for="s in stats" :key="s.period" class="stat-box">
        <span class="ax-label">{{ s.period }}</span>
        <div class="money-in">收 {{ s.income }}</div>
        <div class="money-out">支 {{ s.expense }}</div>
        <b>净 {{ s.net }}</b>
      </div>
    </div>

    <section>
      <h2 class="ax-h2" style="margin-bottom:10px">账目</h2>

      <div v-if="entries.length" class="ledger-filters">
        <div class="ax-seg">
          <button type="button" class="ax-seg-item" :class="{'is-on':filterKind===''}" @click="filterKind=''">全部</button>
          <button v-for="k in KINDS" :key="k.v" type="button" class="ax-seg-item" :class="{'is-on':filterKind===k.v}" @click="filterKind=k.v">{{ k.label }}</button>
        </div>
        <Picker v-model="filterCategory" size="sm" :options="categoryFilterOptions" aria-label="按分类筛选" />
        <Picker v-model="filterTag" size="sm" :options="tagFilterOptions" aria-label="按标签筛选" />
        <button v-if="hasFilter" type="button" class="ax-btn" @click="clearFilters">清除</button>
      </div>

      <template v-if="entries.length">
        <div class="ledger-table-wrap">
          <table class="ledger-table">
            <thead><tr><th>日期</th><th>类型</th><th class="is-num">金额</th><th>账户</th><th>分类</th><th>备注</th><th></th></tr></thead>
            <tbody>
              <tr v-for="e in filteredEntries" :key="e.id">
                <td class="ax-meta">{{ e.day }}</td>
                <td><span class="badge" :class="e.kind==='income'?'is-in':e.kind==='expense'?'is-out':''">{{ kindLabel(e.kind) }}</span></td>
                <td class="is-num" :class="e.kind==='income' ? 'money-in' : e.kind==='expense' ? 'money-out' : ''">
                  {{ e.kind==='income' ? '+' : e.kind==='expense' ? '-' : '' }}¥{{ e.amount }}
                </td>
                <td>{{ valueName(e.tag_values?.[accountDim?.id]) || '—' }}</td>
                <td>{{ categoryOf(e) || '—' }}</td>
                <td class="ax-sub">{{ e.note || '—' }}</td>
                <td class="is-act">
                  <button type="button" class="ax-icon-btn" aria-label="编辑" @click="openEdit(e)"><Icon name="edit" :size="15" /></button>
                  <button type="button" class="ax-icon-btn" aria-label="删除" @click="removeEntry(e.id)"><Icon name="trash" :size="15" /></button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="ledger-cards">
          <div v-for="e in filteredEntries" :key="e.id" class="ledger-card">
            <div class="ledger-card-top">
              <span class="ax-meta">{{ e.day }}</span>
              <span class="badge" :class="e.kind==='income'?'is-in':e.kind==='expense'?'is-out':''">{{ kindLabel(e.kind) }}</span>
              <b class="ledger-card-amount" :class="e.kind==='income' ? 'money-in' : e.kind==='expense' ? 'money-out' : ''">
                {{ e.kind==='income' ? '+' : e.kind==='expense' ? '-' : '' }}¥{{ e.amount }}
              </b>
            </div>
            <div class="ledger-card-meta">
              <span>账户：{{ valueName(e.tag_values?.[accountDim?.id]) || '—' }}</span>
              <span>分类：{{ categoryOf(e) || '—' }}</span>
              <span v-if="e.note">备注：{{ e.note }}</span>
            </div>
            <div class="ledger-card-actions">
              <button type="button" class="ax-btn" @click="openEdit(e)"><Icon name="edit" :size="14" />编辑</button>
              <button type="button" class="ax-btn" @click="removeEntry(e.id)"><Icon name="trash" :size="14" />删除</button>
            </div>
          </div>
        </div>

        <p v-if="!filteredEntries.length" class="ax-hint">没有符合筛选条件的账目</p>
      </template>
      <EmptyState v-else-if="!loading" icon="rows" title="还没有账目" hint="点「记一笔」开始">
        <button type="button" class="ax-btn is-primary" @click="openNew">记第一笔</button>
      </EmptyState>
    </section>

    <!-- 记一笔 -->
    <Sheet :open="entryOpen" :title="editing ? '编辑账目' : '记一笔'" side="right" @close="entryOpen=false">
      <div class="field">
        <label>类型</label>
        <div class="chips">
          <button v-for="k in KINDS" :key="k.v" type="button" class="chip" :class="{on:form.kind===k.v}" @click="form.kind=k.v">{{ k.label }}</button>
        </div>
      </div>
      <div class="field-row">
        <div class="field"><label>金额</label><input v-model="form.amount" inputmode="decimal" placeholder="0.00" @input="formErr=''" /></div>
        <div class="field"><label>日期</label><DateField v-model="form.day" /></div>
      </div>
      <div v-if="form.kind !== 'transfer'" class="field">
        <label>账户</label>
        <Picker v-model="form.accountId" :options="accountOptions" placeholder="请选择账户" @change="formErr=''" />
      </div>
      <div class="field">
        <label>分类</label>
        <div class="chips">
          <button
            v-for="c in catChips" :key="c" type="button" class="chip"
            :class="{ on: form.category === c }"
            @click="form.category = form.category === c ? '' : c"
          >{{ c }}</button>
          <button type="button" class="chip" :class="{ on: addingCat }" @click="addingCat = !addingCat">
            <Icon name="plus" :size="12" />新分类
          </button>
        </div>
        <div v-if="addingCat" class="toolbar" style="margin:8px 0 0">
          <input v-model="newCat" placeholder="输入新分类名称" @keyup.enter="commitNewCat" />
          <button type="button" class="ax-btn is-primary is-sm" @click="commitNewCat">添加</button>
        </div>
      </div>
      <div class="field"><label>备注</label><input v-model="form.note" /></div>
      <div class="toolbar" style="justify-content:flex-end;align-items:center">
        <span v-if="formErr" class="ledger-form-err">{{ formErr }}</span>
        <button type="button" class="ax-btn" @click="entryOpen=false">取消</button>
        <button type="button" class="ax-btn is-primary" @click="saveEntry">保存</button>
      </div>
    </Sheet>

    <!-- 账户 / 分类 字典 -->
    <Sheet :open="dictOpen" :title="dictTab==='account' ? '管理账户' : '管理分类'" side="right" @close="dictOpen=false">
      <div class="ax-seg">
        <button type="button" class="ax-seg-item" :class="{'is-on':dictTab==='account'}" @click="dictTab='account';dictName='';dictInitial=''">账户</button>
        <button type="button" class="ax-seg-item" :class="{'is-on':dictTab==='category'}" @click="dictTab='category';dictName='';dictInitial=''">分类</button>
      </div>
      <div class="field">
        <label>{{ dictTab==='account' ? '新增账户' : '新增分类' }}</label>
        <div class="toolbar">
          <input v-model="dictName" :placeholder="dictTab==='account'?'账户名称':'分类名称'" @keyup.enter="dictTab==='account'?addAccount():addCategory()" />
          <input v-if="dictTab==='account'" v-model="dictInitial" placeholder="初始余额" style="width:130px" />
          <button type="button" class="ax-btn is-primary" @click="dictTab==='account'?addAccount():addCategory()">添加</button>
        </div>
      </div>
      <div class="chips">
        <span v-for="v in (dictTab==='account' ? accounts : categories)" :key="v.id" class="chip">
          {{ v.name }}<template v-if="dictTab==='account' && v.initial_balance"> ({{ v.initial_balance }})</template>
          <button type="button" class="ax-chip-x" aria-label="删除" @click="removeValue(v)"><Icon name="x" :size="12" /></button>
        </span>
      </div>
    </Sheet>
  </div>
</template>
