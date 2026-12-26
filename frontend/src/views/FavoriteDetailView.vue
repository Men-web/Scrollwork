<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'
import Icon from '../components/Icon.vue'
import Sheet from '../components/Sheet.vue'
import { favoritesApi, imagesApi } from '../api/client'
import { formatTime } from '../composables/utils'
import { pushToast, notifyError } from '../composables/toast'
import { confirmDialog } from '../composables/confirm'
import { openLightbox } from '../composables/lightbox'

const route = useRoute()
const router = useRouter()
const fid = computed(() => String(route.params.id || ''))

const item = ref(null)
const loading = ref(true)
const editOpen = ref(false)
const draft = ref({ content: '', images: [] })
const saveState = ref('') // '' | 'dirty' | 'saving' | 'saved'
const uploading = ref(false)
const imageInput = ref(null)
const ta = ref(null)
const titleEditing = ref(false)
const titleDraft = ref('')
const titleInput = ref(null)
const tagOpen = ref(false)
const allTags = ref([])
const newTag = ref('')
const renamingTag = ref(null)
const renameDraft = ref('')
const tagBusy = ref(false)
let tagChain = Promise.resolve()
let timer = null

const statusText = computed(() => {
  if (saveState.value === 'saving') return '自动保存中…'
  if (saveState.value === 'saved') return '已自动保存'
  if (saveState.value === 'dirty') return '有未保存内容'
  return item.value ? formatTime(item.value.created_at) : ''
})

// 图片收藏的 content 兼容旧版首图地址，阅读态不重复当文字显示
const showText = computed(() => {
  const f = item.value
  if (!f) return false
  if (f.kind === 'image' && f.images?.length && (!f.content || f.images.includes(f.content))) return false
  return !!(f.content || '').trim()
})

async function load({ silent = false } = {}) {
  if (!silent) loading.value = true
  try {
    item.value = await favoritesApi.get(fid.value)
  } catch (e) {
    notifyError(e)
    router.replace('/favorites')
  } finally {
    loading.value = false
  }
}
watch(fid, () => { editOpen.value = false; titleEditing.value = false; saveState.value = ''; load() }, { immediate: true })

function startTitleEdit() {
  if (!item.value) return
  titleDraft.value = item.value.title || ''
  titleEditing.value = true
  nextTick(() => titleInput.value?.focus())
}

function cancelTitleEdit() {
  titleEditing.value = false
}

async function saveTitle() {
  if (!titleEditing.value || !item.value) return
  titleEditing.value = false
  const next = titleDraft.value.trim() || null
  if (next === (item.value.title || null)) return
  try {
    item.value = await favoritesApi.update(item.value.id, { title: next })
  } catch (e) { notifyError(e) }
}

// ---- 标签增删改查（当前详情页内完成，不改其它页面） ----
const ARCHIVE_NAME = '归档'
const hasTag = (tid) => !!item.value?.tag_ids?.includes(tid)

async function loadTags() {
  try { allTags.value = await favoritesApi.tags() }
  catch (e) { notifyError(e) }
}

function openTags() {
  newTag.value = ''
  renamingTag.value = null
  loadTags()
  tagOpen.value = true
}

// 串行化标签写入，避免连续点选时旧响应覆盖新结果
function queueTagUpdate(fn) {
  tagChain = tagChain.then(async () => {
    if (!item.value) return
    try {
      item.value = await favoritesApi.update(item.value.id, { tag_ids: fn([...(item.value.tag_ids || [])]) })
    } catch (e) { notifyError(e) }
  })
  return tagChain
}

function toggleTag(tid) {
  queueTagUpdate((ids) => {
    const i = ids.indexOf(tid)
    if (i >= 0) ids.splice(i, 1)
    else ids.push(tid)
    return ids
  })
}

async function addTag() {
  const name = newTag.value.trim()
  if (!name || tagBusy.value) return
  tagBusy.value = true
  let created = null
  try {
    created = await favoritesApi.addTag(name)
    newTag.value = ''
    await loadTags()
  } catch (e) { notifyError(e) }
  finally { tagBusy.value = false }
  if (created) await queueTagUpdate((ids) => (ids.includes(created.id) ? ids : [...ids, created.id]))
}

function startRenameTag(t) {
  renamingTag.value = t.id
  renameDraft.value = t.name
}

async function saveRenameTag() {
  const name = renameDraft.value.trim()
  if (!name) return
  const tid = renamingTag.value
  renamingTag.value = null
  try {
    await favoritesApi.renameTag(tid, name)
    await Promise.all([loadTags(), load({ silent: true })])
    pushToast('标签已改名', 'success')
  } catch (e) { notifyError(e) }
}

async function deleteTag(t) {
  const ok = await confirmDialog({
    title: '删除标签',
    message: `标签「${t.name}」会从所有收藏上摘掉，收藏本身不会被删除。`,
  })
  if (!ok) return
  try {
    await favoritesApi.removeTag(t.id)
    await Promise.all([loadTags(), load({ silent: true })])
    pushToast('标签已删除', 'success')
  } catch (e) { notifyError(e) }
}

function autoSize() {
  if (!ta.value) return
  ta.value.style.height = 'auto'
  ta.value.style.height = Math.max(180, ta.value.scrollHeight) + 'px'
}

function startEdit() {
  if (!item.value) return
  draft.value = { content: item.value.content || '', images: [...(item.value.images || [])] }
  editOpen.value = true
  saveState.value = ''
  nextTick(autoSize)
}

function cancelEdit() {
  clearTimeout(timer)
  editOpen.value = false
  saveState.value = ''
}

function markDirty() {
  saveState.value = 'dirty'
  clearTimeout(timer)
  timer = setTimeout(() => save(), 900)
}

async function save() {
  if (!item.value || !editOpen.value) return true
  clearTimeout(timer)
  saveState.value = 'saving'
  try {
    const body = { content: draft.value.content, images: draft.value.images }
    if (item.value.kind === 'image' && draft.value.images.length) {
      body.content = draft.value.images[0] // 兼容旧版首图字段
    }
    item.value = await favoritesApi.update(item.value.id, body)
    saveState.value = 'saved'
    return true
  } catch (e) {
    saveState.value = 'dirty'
    notifyError(e)
    return false
  }
}

async function onPickImages(e) {
  const files = [...(e.target.files || [])]
  if (!files.length) return
  uploading.value = true
  try {
    for (const file of files) draft.value.images.push(await imagesApi.upload(file))
    pushToast(`已添加 ${files.length} 张图片`, 'success')
    await save()
  } catch (e) { notifyError(e) } finally {
    uploading.value = false
    e.target.value = ''
  }
}

function removeImage(i) {
  draft.value.images.splice(i, 1)
  save()
}

async function remove() {
  const ok = await confirmDialog({ title: '删除这条收藏', message: '删除后无法恢复。' })
  if (!ok) return
  try {
    clearTimeout(timer)
    await favoritesApi.remove(item.value.id)
    pushToast('已删除', 'success')
    router.replace('/favorites')
  } catch (e) { notifyError(e) }
}

function back() {
  if (editOpen.value && (saveState.value === 'dirty' || saveState.value === 'saving')) {
    save().then((ok) => { if (ok) router.push('/favorites') })
  } else {
    router.push('/favorites')
  }
}

onBeforeRouteLeave(async () => {
  if (editOpen.value && saveState.value === 'dirty') return await save()
  return true
})

onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <div class="fd-shell">
    <header class="fd-bar">
      <div class="fd-bar-left">
        <button type="button" class="fd-back" aria-label="返回收藏" @click="back">
          <Icon name="left" :size="18" />
        </button>
        <div class="fd-date">
          <b>{{ item?.title || (item?.kind === 'link' ? '链接收藏' : '收藏') }}</b>
          <span>{{ statusText }}</span>
        </div>
      </div>
      <div v-if="editOpen" class="fd-bar-actions">
        <button type="button" class="ax-btn is-sm" :disabled="uploading" @click="imageInput.click()">
          <Icon name="image" :size="15" />{{ uploading ? '上传中…' : '加图' }}
        </button>
        <input ref="imageInput" type="file" accept="image/*" multiple class="ax-hidden" @change="onPickImages" />
        <button type="button" class="ax-btn is-sm" @click="cancelEdit">完成</button>
      </div>
      <div v-else class="fd-bar-actions">
        <button v-if="item" type="button" class="ax-btn is-sm is-primary" @click="startEdit">
          <Icon name="edit" :size="14" />编辑
        </button>
      </div>
    </header>

    <div v-if="loading" class="fd-empty"><p class="ax-sub">加载中…</p></div>

    <div v-else-if="item">
      <!-- 标题：点一下就能改，失焦或回车自动保存 -->
      <input
        v-if="titleEditing"
        ref="titleInput"
        v-model="titleDraft"
        class="fd-title fd-title-input"
        placeholder="点这里输入标题…"
        @blur="saveTitle"
        @keyup.enter="saveTitle"
        @keyup.esc="cancelTitleEdit"
      />
      <h1 v-else class="fd-title is-editable" title="点击修改标题" @click="startTitleEdit">
        {{ item.title || '点这里加标题' }}
      </h1>

      <!-- 编辑态：文字多行 + 多图 + 加图，停手即自动保存 -->
      <div v-if="editOpen" class="fd-editor">
        <textarea
        ref="ta"
        v-model="draft.content"
        class="fd-ta"
        rows="4"
        :placeholder="item.kind === 'link' ? '网址（自动补全 https）' : '写点什么…'"
        @input="markDirty(); autoSize()"
      />
        <div v-if="draft.images.length" class="fd-imgs">
          <div v-for="(img, i) in draft.images" :key="i" class="fd-img-cell">
            <img :src="img" alt="收藏图片" @click="openLightbox(draft.images, i)" />
            <button type="button" class="fd-img-del" aria-label="移除这张图片" @click="removeImage(i)">
              <Icon name="x" :size="14" />
            </button>
          </div>
        </div>
        <button type="button" class="fd-add-img" :disabled="uploading" @click="imageInput.click()">
          <Icon name="image" :size="16" />{{ uploading ? '上传中…' : '+ 加图（可多选）' }}
        </button>
      </div>

      <!-- 阅读态：整屏全文，无卡片框 -->
      <div v-else class="fd-reader">
        <a
        v-if="item.kind === 'link' && showText"
        :href="item.content"
        target="_blank"
        rel="noopener noreferrer"
        class="fd-link"
      >{{ item.content }} <Icon name="link" :size="15" /></a>
      <p v-else-if="showText" class="fd-text is-editable" title="点击直接编辑" @click="startEdit">{{ item.content }}</p>

      <div v-if="item.images?.length" class="fd-imgs">
        <img
          v-for="(img, i) in item.images"
          :key="i"
          :src="img"
          alt="收藏图片"
          class="fd-img"
          @click="openLightbox(item.images, i, item.title || '')"
        />
      </div>

        <div class="fd-tags">
          <span v-for="t in item.tags" :key="t.id" class="chip on">
            {{ t.name }}
            <button type="button" class="ax-chip-x" aria-label="从这条收藏移除标签" @click="toggleTag(t.id)">
              <Icon name="x" :size="12" />
            </button>
          </span>
          <button type="button" class="chip fd-tag-add" @click="openTags">
            <Icon name="plus" :size="12" />标签
          </button>
        </div>

        <div class="fd-foot">
          <button type="button" class="fd-text-btn is-danger" @click="remove">删除这条收藏</button>
        </div>
      </div>
    </div>

    <Sheet :open="tagOpen" title="管理标签" side="right" @close="tagOpen = false">
      <div class="field">
        <label>新建标签（建好会自动加到这条收藏）</label>
        <div class="toolbar">
          <input v-model="newTag" placeholder="标签名" @keyup.enter="addTag" />
          <button type="button" class="ax-btn is-primary" :disabled="tagBusy" @click="addTag">添加</button>
        </div>
      </div>
      <div class="fd-tag-list">
        <div v-for="t in allTags" :key="t.id" class="fd-tag-row">
          <template v-if="renamingTag === t.id">
            <input v-model="renameDraft" @keyup.enter="saveRenameTag" />
            <button type="button" class="ax-btn is-primary is-sm" @click="saveRenameTag">保存</button>
            <button type="button" class="ax-btn is-sm" @click="renamingTag = null">取消</button>
          </template>
          <template v-else>
            <button type="button" class="chip" :class="{ on: hasTag(t.id) }" @click="toggleTag(t.id)">{{ t.name }}</button>
            <span class="grow" />
            <template v-if="t.name !== ARCHIVE_NAME">
              <button type="button" class="ax-icon-btn" aria-label="重命名标签" @click="startRenameTag(t)">
                <Icon name="edit" :size="15" />
              </button>
              <button type="button" class="ax-icon-btn" aria-label="删除标签" @click="deleteTag(t)">
                <Icon name="trash" :size="15" />
              </button>
            </template>
            <span v-else class="ax-meta">固定</span>
          </template>
        </div>
      </div>
      <p class="ax-sub" style="margin-top:10px">点标签可勾选/取消；「归档」是固定标签，不能改名或删除。</p>
    </Sheet>
  </div>
</template>

<style scoped>
.fd-shell {
  width: 100%;
  min-height: 100%;
  padding: 0 clamp(20px, 4.5vw, 56px) 56px;
}
.fd-bar {
  position: sticky;
  top: 0;
  z-index: 15;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  padding: 14px 0 12px;
  background: color-mix(in srgb, var(--ax-bg) 90%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--ax-line);
}
.fd-bar-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
.fd-back {
  display: inline-grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--ax-fg);
  cursor: pointer;
}
.fd-back:hover { background: var(--ax-sunken); }
.fd-date { display: grid; gap: 1px; min-width: 0; }
.fd-date b {
  font-size: 16px;
  font-weight: 600;
  color: var(--ax-fg);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.fd-date span { font-size: 12px; color: var(--ax-faint); }
.fd-bar-actions { display: flex; align-items: center; gap: 8px; }

.fd-reader, .fd-editor { padding-top: clamp(20px, 4vw, 36px); }
.fd-title {
  margin: 0 0 1em;
  font-family: var(--ax-font-display);
  font-size: clamp(22px, 3vw, 30px);
  line-height: 1.4;
  color: var(--ax-fg);
  overflow-wrap: anywhere;
}
.fd-title.is-editable { cursor: text; }
.fd-title-input {
  display: block;
  width: 100%;
  padding: 0;
  border: 0;
  outline: none;
  background: transparent;
  font-weight: inherit;
}
.fd-title-input::placeholder { color: var(--ax-faint); }
.fd-text {
  margin: 0 0 1.2em;
  font-family: var(--ax-font-read);
  font-size: clamp(17px, 2.2vw, 20px);
  line-height: 1.95;
  letter-spacing: .02em;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  color: var(--ax-fg);
}
.fd-text.is-editable { cursor: text; }
.fd-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 1.2em;
  font-family: var(--ax-font-read);
  font-size: clamp(16px, 2vw, 19px);
  line-height: 1.7;
  color: var(--ax-accent);
  text-decoration: none;
  overflow-wrap: anywhere;
}
.fd-link:hover { text-decoration: underline; }

.fd-imgs { display: grid; gap: 14px; margin: 4px 0 22px; }
.fd-img-cell { position: relative; }
.fd-img-cell img {
  display: block;
  width: 100%;
  max-width: 100%;
  height: auto;
  border-radius: 4px;
  cursor: zoom-in;
}
.fd-img {
  display: block;
  width: 100%;
  max-width: 100%;
  height: auto;
  border-radius: 4px;
  cursor: zoom-in;
}
.fd-img-del {
  position: absolute;
  top: 8px;
  right: 8px;
  display: inline-grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border: 0;
  border-radius: 50%;
  background: color-mix(in srgb, var(--ax-bg) 82%, transparent);
  color: var(--ax-fg);
  cursor: pointer;
}
.fd-img-del:hover { background: var(--ax-danger-soft); color: var(--ax-danger); }
.fd-add-img {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border: 1px dashed var(--ax-line-strong);
  border-radius: var(--ax-radius-sm);
  background: transparent;
  color: var(--ax-muted);
  cursor: pointer;
}
.fd-add-img:hover { color: var(--ax-accent); border-color: var(--ax-accent); }

.fd-ta {
  display: block;
  width: 100%;
  min-height: 180px;
  padding: 0;
  border: 0;
  outline: none;
  resize: none;
  overflow: hidden;
  background: transparent;
  color: var(--ax-fg);
  font-family: var(--ax-font-read);
  font-size: clamp(17px, 2.2vw, 20px);
  line-height: 1.95;
  letter-spacing: .02em;
}
.fd-tags { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 8px 0 0; }
.fd-tags .chip { display: inline-flex; align-items: center; gap: 4px; }
.fd-tag-add { border-style: dashed; }
.fd-tag-list { display: grid; gap: 8px; }
.fd-tag-row { display: flex; align-items: center; gap: 6px; min-height: 36px; }
.fd-tag-row input { flex: 1; min-width: 0; }
.fd-tag-row .grow { flex: 1; }
.fd-foot {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  margin-top: 44px;
  padding-top: 14px;
  border-top: 1px solid var(--ax-line);
}
.fd-text-btn {
  border: 0;
  background: none;
  padding: 4px 0;
  font: inherit;
  font-size: 13px;
  color: var(--ax-faint);
  cursor: pointer;
}
.fd-text-btn:hover { color: var(--ax-danger); }
.fd-empty { padding: 64px 0; text-align: center; color: var(--ax-muted); }

@media (max-width: 900px) {
  .fd-shell { padding: 0 18px calc(36px + env(safe-area-inset-bottom)); }
  .fd-bar { padding: 10px 0; flex-wrap: nowrap; gap: 6px; }
  .fd-bar-left { flex: 1; min-width: 0; gap: 4px; }
  .fd-bar-actions { gap: 4px; flex: none; }
}

.ax-root:has(.fd-shell) .ax-fab { display: none; }
</style>
