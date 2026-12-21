<script setup>
import { ref, computed, onMounted } from 'vue'
import Icon from '../components/Icon.vue'
import EmptyState from '../components/EmptyState.vue'
import Sheet from '../components/Sheet.vue'
import { ledgerApi } from '../api/client'
import { pushToast, notifyError } from '../composables/toast'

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

const accounts = computed(() => values.value[accountDim.value?.id] || [])
const categories = computed(() => values.value[categoryDim.value?.id] || [])
const accountDim = computed(() => dims.value.find((d) => d.name === ACCOUNT_DIM))
const categoryDim = computed(() => dims.value.find((d) => d.name === CATEGORY_DIM))

const entryOpen = ref(false)
const editing = ref(null)
const form = ref({ kind: 'expense', amount: '', day: new Date().toISOString().slice(0, 10), accountId: '', category: '', note: '' })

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
    const res = await ledgerApi.entries({ limit: 200 })
    entries.value = res.items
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
  form.value = { kind: 'expense', amount: '', day: new Date().toISOString().slice(0, 10), accountId: accounts.value[0]?.id || '', category: '', note: '' }
  entryOpen.value = true
}

function openEdit(e) {
  editing.value = e
  const acctVal = accountDim.value ? e.tag_values?.[accountDim.value.id] : ''
  form.value = {
    kind: e.kind || 'expense', amount: e.amount, day: e.day,
    accountId: acctVal || '', category: e.category || '', note: e.note || '',
  }
  entryOpen.value = true
}

async function saveEntry() {
  if (!form.value.amount) return pushToast('请填金额', 'error')
  if (!form.value.accountId && form.value.kind !== 'transfer') return pushToast('请选择账户', 'error')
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
  if (!confirm('删除这笔账？') || !id) return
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
  if (!confirm(`删除「${v.name}」？相关账目会解除关联。`)) return
  try { await ledgerApi.removeValue(v.id); await load() }
  catch (e) { notifyError(e) }
}

function openDict(tab) { dictTab.value = tab; dictName.value = ''; dictInitial.value = ''; dictOpen.value = true }

onMounted(load)
</script>

<template>
  <div class="ax-page">
    <div class="ax-page-head">
      <div>
        <h1 class="ax-h1">账本</h1>
      </div>
      <div class="ax-head-actions">
        <button type="button" class="ax-btn" @click="openDict('account')"><Icon name="rows" :size="16" />账户</button>
        <button type="button" class="ax-btn" @click="openDict('category')"><Icon name="rows" :size="16" />分类</button>
        <button type="button" class="ax-btn is-primary" @click="openNew"><Icon name="plus" />记一笔</button>
      </div>
    </div>

    <div class="stat-row">
      <div v-for="b in balance" :key="b.value_id" class="stat-box">
        <span class="ax-label">{{ b.name }}</span>
        <b>¥ {{ b.balance }}</b>
      </div>
      <div v-if="!balance.length" class="ax-hint">到「账户」里添加一个账户（如微信、支付宝）并填初始余额，就能看到余额。</div>
    </div>

    <div class="toolbar">
      <span class="ax-label">统计</span>
      <div class="seg">
        <button type="button" :class="{on:statGroup==='month'}" @click="statGroup='month';loadStats()">按月</button>
        <button type="button" :class="{on:statGroup==='week'}" @click="statGroup='week';loadStats()">按周</button>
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
      <div v-if="entries.length" style="background:var(--ax-surface);border:var(--line);border-radius:var(--ax-radius);overflow:hidden">
        <table class="ledger-table">
          <thead><tr><th>日期</th><th>类型</th><th>金额</th><th>账户</th><th>分类</th><th>备注</th><th></th></tr></thead>
          <tbody>
            <tr v-for="e in entries" :key="e.id">
              <td class="ax-meta">{{ e.day }}</td>
              <td>
                <span class="chip" :class="e.kind==='income'?'on':''">{{ KINDS.find(k=>k.v===e.kind)?.label || '支出' }}</span>
              </td>
              <td :class="e.kind==='income' ? 'money-in' : 'money-out'">
                {{ e.kind==='income' ? '+' : e.kind==='expense' ? '-' : '' }}¥{{ e.amount }}
              </td>
              <td>{{ valueName(e.tag_values?.[accountDim?.id]) || '—' }}</td>
              <td>{{ e.category || '—' }}</td>
              <td class="ax-sub">{{ e.note || '—' }}</td>
              <td>
                <button type="button" class="ax-icon-btn" @click="openEdit(e)"><Icon name="edit" :size="15" /></button>
                <button type="button" class="ax-icon-btn" @click="removeEntry(e.id)"><Icon name="trash" :size="15" /></button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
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
        <div class="field"><label>金额</label><input v-model="form.amount" inputmode="decimal" placeholder="0.00" /></div>
        <div class="field"><label>日期</label><input type="date" v-model="form.day" /></div>
      </div>
      <div v-if="form.kind !== 'transfer'" class="field">
        <label>账户</label>
        <select v-model="form.accountId">
          <option value="">请选择</option>
          <option v-for="a in accounts" :key="a.id" :value="a.id">{{ a.name }}</option>
        </select>
      </div>
      <div class="field">
        <label>分类（可直接输入新分类）</label>
        <input v-model="form.category" list="category-options" placeholder="如 餐饮 / 交通 / 工资" />
        <datalist id="category-options">
          <option v-for="c in categories" :key="c.id" :value="c.name" />
        </datalist>
      </div>
      <div class="field"><label>备注（可选）</label><input v-model="form.note" /></div>
      <div class="toolbar" style="justify-content:flex-end">
        <button type="button" class="ax-btn" @click="entryOpen=false">取消</button>
        <button type="button" class="ax-btn is-primary" @click="saveEntry">保存</button>
      </div>
    </Sheet>

    <!-- 账户 / 分类 字典 -->
    <Sheet :open="dictOpen" :title="dictTab==='account' ? '管理账户' : '管理分类'" side="right" @close="dictOpen=false">
      <div class="seg">
        <button type="button" :class="{on:dictTab==='account'}" @click="dictTab='account';dictName='';dictInitial=''">账户</button>
        <button type="button" :class="{on:dictTab==='category'}" @click="dictTab='category';dictName='';dictInitial=''">分类</button>
      </div>
      <div class="field">
        <label>{{ dictTab==='account' ? '新增账户' : '新增分类' }}</label>
        <div class="toolbar">
          <input v-model="dictName" :placeholder="dictTab==='account'?'如 微信':'如 餐饮'" @keyup.enter="dictTab==='account'?addAccount():addCategory()" />
          <input v-if="dictTab==='account'" v-model="dictInitial" placeholder="初始余额(可选)" style="width:130px" />
          <button type="button" class="ax-btn is-primary" @click="dictTab==='account'?addAccount():addCategory()">添加</button>
        </div>
      </div>
      <div class="chips">
        <span v-for="v in (dictTab==='account' ? accounts : categories)" :key="v.id" class="chip">
          {{ v.name }}<template v-if="dictTab==='account' && v.initial_balance"> ({{ v.initial_balance }})</template>
          <button type="button" class="ax-icon-btn" style="width:18px;height:18px" @click="removeValue(v)"><Icon name="x" :size="12" /></button>
        </span>
      </div>
    </Sheet>
  </div>
</template>
