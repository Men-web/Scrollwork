<script setup>
import { reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import Icon from '../components/Icon.vue'
import { importApi } from '../api/client'
import { pushToast, notifyError } from '../composables/toast'

const echoInput = ref(null)
const kuhuaDirInput = ref(null)
const kuhuaZipInput = ref(null)

const META = {
  echo: {
    title: 'Echo 备份',
    desc: '选 echo-snapshot 的 ZIP，只导日记（跳过已删除），图片不导',
    icon: 'download',
  },
  kuhua: {
    title: '可话「我的动态」',
    desc: '选整个「我的动态」文件夹或它的 ZIP，按时间戳进日记并带上图片',
    icon: 'doc',
  },
}

function blank() {
  return { files: [], label: '', size: 0, preview: null, result: null, busy: false, committing: false, error: '' }
}
const src = reactive({ echo: blank(), kuhua: blank() })

function fmtSize(n) {
  if (!n) return '0 B'
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}

function openPicker(key, which) {
  if (which === 'dir') kuhuaDirInput.value?.click()
  else if (which === 'zip') kuhuaZipInput.value?.click()
  else echoInput.value?.click()
}

async function onPick(key, e) {
  const files = [...(e.target.files || [])]
  e.target.value = ''
  if (!files.length) return
  const s = src[key]
  s.files = files
  s.size = files.reduce((sum, f) => sum + (f.size || 0), 0)
  s.label = files.length > 1 ? `${files.length} 个文件` : (files[0].name || '已选择')
  s.preview = null
  s.result = null
  s.error = ''
  await preview(key)
}

async function preview(key) {
  const s = src[key]
  s.busy = true
  s.error = ''
  try {
    s.preview = await importApi.run(key, s.files, true)
  } catch (e) {
    s.error = e?.message || '预检失败'
    notifyError(e)
  } finally {
    s.busy = false
  }
}

async function commit(key) {
  const s = src[key]
  if (s.committing || !s.preview || !s.preview.to_import) return
  s.committing = true
  s.error = ''
  try {
    s.result = await importApi.run(key, s.files, false)
    pushToast(`已导入 ${s.result.imported} 条日记`, 'success')
  } catch (e) {
    s.error = e?.message || '导入失败'
    notifyError(e)
  } finally {
    s.committing = false
  }
}

function done(s) {
  return s.result && s.result.dry_run === false
}
</script>

<template>
  <div class="ax-page import-page">
    <div class="ax-page-head">
      <div>
        <h1 class="ax-h1">导入</h1>
        <p class="ax-sub">只导日记；预检只看条数、日期范围和图片匹配，不显示正文。重复导入会自动跳过已存在的条目。</p>
      </div>
      <div class="ax-head-actions">
        <div class="ax-head-sub">
          <RouterLink to="/diary" class="ax-btn is-ghost"><Icon name="diary" :size="15" />去看日记</RouterLink>
        </div>
      </div>
    </div>

    <div class="import-grid">
      <section v-for="key in ['echo', 'kuhua']" :key="key" class="panel import-card">
        <div class="import-head">
          <span class="import-ico"><Icon :name="META[key].icon" :size="18" /></span>
          <div class="import-title">
            <h2>{{ META[key].title }}</h2>
            <p class="ax-sub">{{ META[key].desc }}</p>
          </div>
        </div>

        <div class="import-pick">
          <button v-if="key === 'echo'" type="button" class="ax-btn is-primary" @click="openPicker(key, 'file')">
            <Icon name="folder" :size="15" />选择备份 ZIP
          </button>
          <template v-else>
            <button type="button" class="ax-btn is-primary" @click="openPicker(key, 'dir')">
              <Icon name="folder" :size="15" />选择文件夹
            </button>
            <button type="button" class="ax-btn" @click="openPicker(key, 'zip')">选 ZIP</button>
          </template>
        </div>

        <div v-if="src[key].label" class="import-file">
          <span class="import-file-name">{{ src[key].label }}</span>
          <span class="ax-hint">{{ src[key].files.length }} 个文件 · {{ fmtSize(src[key].size) }}</span>
          <button type="button" class="ax-btn is-ghost is-sm" :disabled="src[key].busy || src[key].committing" @click="preview(key)">重检</button>
        </div>

        <div v-if="src[key].busy" class="import-note">正在预检…</div>
        <div v-else-if="src[key].error" class="import-note is-err">{{ src[key].error }}</div>

        <template v-else-if="src[key].preview">
          <div class="import-stats">
            <div class="import-main">
              <b>{{ src[key].preview.to_import }}</b>
              <span>本次可导入</span>
            </div>
            <div class="import-cell"><b>{{ src[key].preview.valid }}</b><span>有效条目</span></div>
            <div class="import-cell"><b>{{ src[key].preview.existing }}</b><span>已存在</span></div>
            <div class="import-cell"><b>{{ src[key].preview.total }}</b><span>来源总数</span></div>
          </div>

          <div class="import-meta">
            <span v-if="src[key].preview.date_from">日期 {{ src[key].preview.date_from }} ~ {{ src[key].preview.date_to }}</span>
            <span v-if="src[key].preview.skipped_deleted">已删除跳过 {{ src[key].preview.skipped_deleted }}</span>
            <span v-if="src[key].preview.skipped_empty || src[key].preview.skipped_invalid">
              空/无效跳过 {{ (src[key].preview.skipped_empty || 0) + (src[key].preview.skipped_invalid || 0) }}
            </span>
            <span v-if="key === 'kuhua'">
              图片匹配 {{ src[key].preview.images_matched }}/{{ src[key].preview.image_markers }} 处（可用 {{ src[key].preview.images_available }} 张）
            </span>
          </div>

          <ul v-if="src[key].preview.warnings?.length" class="import-warns">
            <li v-for="(w, i) in src[key].preview.warnings" :key="i">{{ w }}</li>
          </ul>

          <div v-if="done(src[key])" class="import-result">
            <Icon name="check" :size="16" />
            <div>
              <b>已导入 {{ src[key].result.imported }} 条日记</b>
              <span v-if="key === 'kuhua' && src[key].result.images_saved">，新增图片 {{ src[key].result.images_saved }} 张</span>
              <span v-if="src[key].result.existing">，跳过已存在 {{ src[key].result.existing }} 条</span>
              <span v-if="src[key].result.skipped_deleted">，忽略已删除 {{ src[key].result.skipped_deleted }} 条</span>
            </div>
          </div>

          <button
            v-else
            type="button"
            class="ax-btn is-primary is-block import-go"
            :disabled="!src[key].preview.to_import || src[key].committing"
            @click="commit(key)"
          >
            {{ src[key].committing ? '导入中…' : src[key].preview.to_import ? `确认导入 ${src[key].preview.to_import} 条` : '没有需要导入的新条目' }}
          </button>
        </template>

        <p v-else class="ax-hint import-empty">还没选择来源文件。</p>
      </section>
    </div>

    <input ref="echoInput" type="file" accept=".zip,application/zip" class="ax-hidden" @change="onPick('echo', $event)" />
    <input ref="kuhuaDirInput" type="file" webkitdirectory directory multiple class="ax-hidden" @change="onPick('kuhua', $event)" />
    <input ref="kuhuaZipInput" type="file" accept=".zip,application/zip" class="ax-hidden" @change="onPick('kuhua', $event)" />

    <section class="panel import-tips">
      <h2>说明</h2>
      <ul>
        <li><b>Echo 备份：</b>ZIP 里的 SQLite 只有日记表会导入，收藏、账本等其他表忽略；备份不含图片，只导文字。</li>
        <li><b>可话动态：</b>每条动态按时间戳日期进日记，正文里的图片引用会替换成内嵌图片；文件夹选择在电脑浏览器上使用，手机可先把文件夹压成 ZIP。</li>
        <li><b>重复导入：</b>按来源和原始记录生成固定 ID，已存在直接跳过，不会新增副本，也不会覆盖你后来改过的内容。</li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.import-page { display: grid; gap: 16px; }
.import-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(330px, 1fr)); gap: 16px; align-items: start; }
.import-card { gap: 12px; align-content: start; }
.import-head { display: flex; gap: 10px; align-items: flex-start; }
.import-ico { width: 34px; height: 34px; flex: none; display: grid; place-items: center; border-radius: 10px; background: var(--ax-accent-soft); color: var(--ax-accent); }
.import-title { display: grid; gap: 2px; min-width: 0; }
.import-title h2 { font-size: 16px; }
.import-title .ax-sub { margin-top: 0; font-size: 12px; line-height: 1.45; }
.import-pick { display: flex; flex-wrap: wrap; gap: 8px; }
.import-file { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 8px 10px; border: var(--line); border-radius: var(--ax-radius-sm); background: var(--ax-sunken); }
.import-file-name { font-size: 12px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 180px; }
.import-file .ax-hint { flex: 1; min-width: 80px; }
.import-note { padding: 10px 12px; border-radius: var(--ax-radius-sm); background: var(--ax-sunken); color: var(--ax-muted); font-size: 12px; }
.import-note.is-err { background: var(--ax-danger-soft); color: var(--ax-danger); }
.import-stats { display: grid; grid-template-columns: 1.25fr repeat(3, 1fr); gap: 8px; }
.import-main, .import-cell { display: grid; gap: 2px; padding: 10px 10px 8px; border: var(--line); border-radius: var(--ax-radius-sm); background: var(--ax-surface); min-width: 0; }
.import-main { background: var(--ax-accent-soft); border-color: transparent; }
.import-main b { font-family: var(--ax-font-mono); font-size: 24px; line-height: 1.1; color: var(--ax-accent); }
.import-main span, .import-cell span { font-size: 11px; color: var(--ax-faint); white-space: nowrap; }
.import-cell b { font-family: var(--ax-font-mono); font-size: 17px; line-height: 1.1; }
.import-meta { display: flex; flex-wrap: wrap; gap: 6px 12px; font-size: 12px; color: var(--ax-muted); }
.import-meta span { position: relative; }
.import-meta span + span::before { content: '·'; position: absolute; left: -8px; color: var(--ax-faint); }
.import-warns { display: grid; gap: 4px; padding: 8px 10px; border-radius: var(--ax-radius-sm); background: var(--ax-sunken); color: var(--ax-muted); font-size: 12px; }
.import-warns li { padding-left: 12px; position: relative; }
.import-warns li::before { content: '·'; position: absolute; left: 2px; }
.import-result { display: flex; gap: 8px; align-items: flex-start; padding: 10px 12px; border-radius: var(--ax-radius-sm); background: var(--ax-accent-soft); color: var(--ax-fg); font-size: 13px; line-height: 1.5; }
.import-result .ax-ico { color: var(--ax-accent); margin-top: 1px; }
.import-result b { color: var(--ax-accent); }
.import-go { margin-top: 2px; }
.import-empty { font-size: 12px; }
.import-tips { gap: 8px; padding: 16px 18px; }
.import-tips h2 { font-size: 14px; }
.import-tips ul { display: grid; gap: 5px; font-size: 12px; color: var(--ax-muted); line-height: 1.55; }
.import-tips b { color: var(--ax-fg); font-weight: 600; }
@media (max-width: 560px) {
  .import-stats { grid-template-columns: repeat(2, 1fr); }
}
</style>
