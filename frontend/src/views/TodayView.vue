<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../components/Icon.vue'
import { recordsApi, favoritesApi, filesApi, ledgerApi, sessionsApi } from '../api/client'
import { dayLabel } from '../composables/utils'

const router = useRouter()
const loading = ref(true)
const data = ref({ records: 0, favorites: 0, files: 0, sessions: 0, recent: [], balance: [] })

onMounted(async () => {
  try {
    const [recs, favs, files, sessions] = await Promise.all([
      recordsApi.list({ limit: 5 }),
      favoritesApi.list({ limit: 1 }),
      filesApi.list({ limit: 1 }),
      sessionsApi.list(),
    ])
    const dims = await ledgerApi.dims()
    let balance = []
    const acct = dims.find((d) => ['账户', 'account'].includes(d.name))
    if (acct) balance = await ledgerApi.balance(acct.id)
    data.value = {
      records: recs.total, favorites: favs.total, files: files.total, sessions: sessions.length,
      recent: recs.items, balance,
    }
  } finally {
    loading.value = false
  }
})

const cards = [
  { label: '日记', icon: 'diary', to: '/diary', key: 'records' },
  { label: '收藏', icon: 'bookmark', to: '/favorites', key: 'favorites' },
  { label: '文件', icon: 'folder', to: '/files', key: 'files' },
  { label: '会话', icon: 'chat', to: '/chat', key: 'sessions' },
]
</script>

<template>
  <div class="ax-page">
    <div class="ax-page-head">
      <h1 class="ax-h1">今日</h1>
    </div>

    <div class="cards">
      <button v-for="c in cards" :key="c.key" type="button" class="card" @click="router.push(c.to)">
        <Icon :name="c.icon" :size="22" />
        <span class="ax-label">{{ c.label }}</span>
        <b class="ax-h2">{{ data[c.key] }}</b>
      </button>
    </div>

    <section v-if="data.balance.length" class="panel">
      <h2 class="ax-h2">账户余额</h2>
      <div class="stat-row" style="margin:0">
        <div v-for="b in data.balance" :key="b.value_id" class="stat-box">
          <span class="ax-label">{{ b.name }}</span>
          <b>¥ {{ b.balance }}</b>
        </div>
      </div>
    </section>

    <section>
      <div class="ax-page-head" style="margin-bottom:10px">
        <div><h2 class="ax-h2">最近的日记</h2></div>
        <button type="button" class="ax-btn" @click="router.push('/diary')">查看全部</button>
      </div>
      <div v-if="data.recent.length" class="cards">
        <div v-for="r in data.recent" :key="r.id" class="card">
          <div class="ax-label">{{ dayLabel(r.day) }} · {{ r.day }}</div>
          <div class="card-title">{{ r.title || '无标题' }}</div>
          <p class="ax-sub">{{ r.content.slice(0, 80) }}</p>
        </div>
      </div>
      <div v-else class="empty">
        <Icon name="diary" :size="40" />
        <div class="ax-h2">还没有日记</div>
        <button type="button" class="ax-btn is-primary" @click="router.push('/diary')">写第一篇</button>
      </div>
    </section>
  </div>
</template>
