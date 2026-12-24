<script setup>
/**
 * 聊天页：对话功能尚未接入后端，会话与消息列表为空，不展示演示数据。
 */
import { computed, ref } from 'vue'
import Icon from '../components/Icon.vue'
import { pushToast } from '../composables/toast'

const sessions = ref([])
const active = ref('')
const draft = ref('')

const session = computed(() => sessions.value.find((s) => s.id === active.value) || { title: '新会话', msgs: [] })

function pick(id) {
  active.value = id
}

function send() {
  if (!draft.value.trim()) return
  pushToast('对话功能暂未接入', 'info')
}

function notWired(what) {
  pushToast(`${what}：暂未接入`, 'info')
}
</script>

<template>
  <div class="ax-page ch-page">
    <div class="ax-page-head">
      <div>
        <h1 class="ax-h1">聊天</h1>
      </div>
      <div class="ax-head-actions">
        <button type="button" class="ax-btn is-primary" @click="notWired('新会话')"><Icon name="plus" />新会话</button>
      </div>
    </div>

    <div class="ch-layout">
      <aside class="ch-sessions" aria-label="会话列表">
        <p v-if="!sessions.length" class="ax-sub ch-empty-hint">暂无会话</p>
        <button
          v-for="s in sessions"
          :key="s.id"
          type="button"
          class="ch-session"
          :class="{ 'is-on': s.id === active }"
          @click="pick(s.id)"
        >
          <b>{{ s.title }}</b>
          <small>{{ s.updated }}</small>
        </button>
      </aside>

      <section class="ch-thread">
        <header class="ch-head">
          <span class="ch-head-title">{{ session.title }}</span>
        </header>

        <div class="ch-msgs">
          <p v-if="!session.msgs.length" class="ax-sub ch-empty-hint">暂无消息</p>
          <template v-for="(m, i) in session.msgs" :key="active + i">
            <div v-if="m.role === 'trigger'" class="ch-trigger">{{ m.text }}</div>
            <div v-else class="ch-msg" :class="m.role === 'user' ? 'is-user' : 'is-ai'">
              <span v-if="m.role === 'assistant'" class="ch-avatar" aria-hidden="true">声</span>
              <div class="ch-bubble">{{ m.text }}</div>
              <span class="ax-meta ch-time">{{ m.time }}</span>
            </div>
          </template>

        </div>

        <form class="ch-composer" @submit.prevent="send">
          <button type="button" class="ax-icon-btn" aria-label="附件" @click="notWired('上传附件')"><Icon name="clip" :size="17" /></button>
          <textarea
            v-model="draft"
            rows="1"
            placeholder="说点什么…"
            @keydown.enter.exact.prevent="send"
          />
          <button type="button" class="ax-icon-btn" aria-label="语音" @click="notWired('语音输入')"><Icon name="mic" :size="17" /></button>
          <button type="submit" class="ax-btn is-primary" aria-label="发送"><Icon name="send" :size="16" /></button>
        </form>
      </section>
    </div>
  </div>
</template>

<style scoped>
.ch-page { display: grid; gap: var(--gap); }
.ch-layout {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  gap: var(--gap);
  align-items: start;
}

.ch-sessions { display: grid; gap: 4px; align-content: start; }
.ch-session {
  display: grid; gap: 2px;
  padding: 10px 12px;
  border: 1px solid transparent; border-radius: var(--ax-radius-sm);
  background: transparent; color: var(--ax-fg);
  font: inherit; text-align: left; cursor: pointer;
  transition: background-color var(--ax-dur) var(--ax-ease), border-color var(--ax-dur) var(--ax-ease),
    transform var(--ax-dur) var(--ax-ease);
}
.ch-session:hover { background: var(--ax-sunken); }
.ch-session:active { transform: scale(0.985); }
.ch-session.is-on {
  background: var(--ax-accent-soft);
  border-color: color-mix(in srgb, var(--ax-accent) 28%, transparent);
  color: var(--ax-accent);
}
.ch-session b { font-size: 13.5px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ch-session small { font-size: 11.5px; color: var(--ax-faint); }

.ch-thread {
  display: grid; grid-template-rows: auto 1fr auto;
  min-height: min(560px, calc(100dvh - 220px));
  border: var(--line); border-radius: var(--ax-radius);
  background: var(--ax-surface);
  box-shadow: var(--ax-shadow);
  overflow: hidden;
}
.ch-empty-hint { padding: 10px 12px; margin: 0; }
.ch-head {
  display: flex; align-items: center; gap: 10px;
  padding: 12px 16px;
  border-bottom: var(--line);
  background: var(--ax-glass);
}
.ch-head-title { font-family: var(--ax-font-display); font-weight: var(--ax-title-w); font-size: 15px; }

.ch-msgs {
  display: flex; flex-direction: column; gap: 14px;
  padding: 18px 16px;
  overflow-y: auto;
}
.ch-trigger {
  align-self: center;
  padding: 3px 11px;
  border-radius: var(--ax-chip-radius);
  background: var(--ax-sunken); color: var(--ax-faint);
  font-size: 12px;
}
.ch-msg { display: flex; align-items: flex-end; gap: 8px; max-width: 82%; animation: ax-rise var(--ax-dur-slow) var(--ax-ease-out) both; }
.ch-msg.is-user { align-self: flex-end; flex-direction: row-reverse; }
.ch-msg.is-ai { align-self: flex-start; }
.ch-avatar {
  flex: none;
  display: grid; place-items: center;
  width: 28px; height: 28px;
  border-radius: 10px;
  background: var(--ax-accent); color: var(--ax-accent-fg);
  font-size: 13px; font-weight: 700;
}
.ch-bubble {
  padding: 10px 14px;
  border-radius: var(--ax-radius-bubble);
  line-height: 1.65;
  white-space: pre-wrap; overflow-wrap: anywhere;
  box-shadow: var(--ax-shadow);
}
.ch-msg.is-user .ch-bubble {
  background: var(--ax-self-bg); color: var(--ax-self-fg);
  border-bottom-right-radius: 4px;
}
.ch-msg.is-ai .ch-bubble {
  background: var(--ax-other-bg); color: var(--ax-other-fg);
  border: var(--line);
  border-bottom-left-radius: 4px;
}
.ch-time { flex: none; padding-bottom: 2px; }

.ch-typing { display: inline-flex; align-items: center; gap: 5px; padding: 14px 16px; }
.ch-typing i {
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--ax-faint);
  animation: ax-pulse 1s var(--ax-ease) infinite;
}
.ch-typing i:nth-child(2) { animation-delay: 150ms; }
.ch-typing i:nth-child(3) { animation-delay: 300ms; }

.ch-composer {
  display: flex; align-items: flex-end; gap: 8px;
  padding: 12px 14px;
  border-top: var(--line);
  background: var(--ax-glass);
}
.ch-composer textarea {
  flex: 1; min-width: 0;
  resize: none;
  max-height: 120px;
  padding: 10px 12px;
  border: var(--line-strong); border-radius: var(--ax-radius-sm);
  background: var(--ax-surface); color: var(--ax-fg);
  font: inherit; line-height: 1.5; outline: 0;
  transition: border-color var(--ax-dur) var(--ax-ease), box-shadow var(--ax-dur) var(--ax-ease);
}
.ch-composer textarea:focus { border-color: var(--ax-accent); box-shadow: var(--ax-ring); }

@media (max-width: 900px) {
  .ch-layout { grid-template-columns: minmax(0, 1fr); }
  /* 窄屏：会话列表变成横向一排胶囊 */
  .ch-sessions { grid-auto-flow: column; grid-auto-columns: max-content; overflow-x: auto; padding-bottom: 4px; }
  .ch-session { padding: 8px 12px; }
  .ch-session small { display: none; }
  .ch-thread { min-height: calc(100dvh - 260px); }
  .ch-msg { max-width: 92%; }
}
</style>
