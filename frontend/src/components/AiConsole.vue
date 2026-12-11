<script setup>
import { computed, nextTick, ref, watch } from 'vue'

const props = defineProps({
  entries: { type: Array, default: () => [] },
  open: { type: Boolean, default: false },
})

const emit = defineEmits(['update:open', 'clear'])

const bodyRef = ref(null)

const isRunning = computed(() => props.entries.some((entry) => entry.status === 'running'))

const latestEntry = computed(() =>
  props.entries.length ? props.entries[props.entries.length - 1] : null
)

const statusTicker = computed(() => {
  if (!latestEntry.value) {
    return 'Ready — run Check Prompt or Generate to inspect model calls'
  }
  const e = latestEntry.value
  const stateWord =
    e.status === 'running'
      ? 'running...'
      : e.status === 'ok'
        ? 'done'
        : e.status === 'blocked'
          ? 'blocked'
          : 'error'
  return `${e.title} · ${e.model} · ${stateWord}`
})

function formatDuration(ms) {
  if (ms === null || ms === undefined) return ''
  if (ms < 1000) return `${Math.round(ms)}ms`
  return `${(ms / 1000).toFixed(1)}s`
}

function statusLabel(status) {
  if (status === 'running') return 'RUNNING'
  if (status === 'ok') return 'OK'
  if (status === 'blocked') return 'BLOCKED'
  return 'ERROR'
}

async function scrollToLatest() {
  if (!props.open) return
  await nextTick()
  if (bodyRef.value) {
    bodyRef.value.scrollTop = bodyRef.value.scrollHeight
  }
}

watch(
  () => [props.open, props.entries],
  () => {
    scrollToLatest()
  },
  { deep: true }
)
</script>

<template>
  <section class="ai-console" aria-label="AI instruction stream">
    <div
      class="console-bar"
      role="button"
      tabindex="0"
      :aria-expanded="open"
      @click="emit('update:open', !open)"
      @keydown.enter.prevent="emit('update:open', !open)"
      @keydown.space.prevent="emit('update:open', !open)"
    >
      <div class="bar-left">
        <span class="status-sq" :class="{ running: isRunning }" aria-hidden="true" />
        <span class="bar-title">AI Stream</span>
        <span class="bar-divider" aria-hidden="true">/</span>
        <span class="bar-ticker">{{ statusTicker }}</span>
      </div>

      <div class="bar-right tabular">
        <span class="call-count">
          {{ entries.length }} {{ entries.length === 1 ? 'call' : 'calls' }}
        </span>
        <button
          v-if="open && entries.length"
          type="button"
          class="bar-action"
          @click.stop="emit('clear')"
        >
          Clear
        </button>
        <span class="toggle-hint">
          {{ open ? 'Collapse ▼' : 'Open Console ▲' }}
        </span>
      </div>
    </div>

    <div v-if="open" ref="bodyRef" class="console-body">
      <div v-if="!entries.length" class="empty-stream">
        Prompts, model parameters (`gemini-decision-1` &amp; `gemini-nano-banana-3`), and API
        responses will stream here as you move through Brief → Preview → Refine → Export.
      </div>

      <article v-for="entry in entries" :key="entry.id" class="stream-entry">
        <div class="entry-meta tabular">
          <div class="entry-meta-left">
            <span class="entry-time">{{ entry.timestamp }}</span>
            <span class="step-badge">{{ entry.step }}</span>
            <strong class="entry-title">{{ entry.title }}</strong>
            <span class="entry-model">{{ entry.model }}</span>
            <span class="entry-endpoint">{{ entry.endpoint }}</span>
          </div>

          <div class="entry-meta-right">
            <span v-if="entry.durationMs !== undefined && entry.durationMs !== null" class="entry-dur">
              {{ formatDuration(entry.durationMs) }}
            </span>
            <span class="state-badge" :class="`state-${entry.status}`">
              {{ statusLabel(entry.status) }}
            </span>
          </div>
        </div>

        <div v-if="entry.config" class="config-line">
          <span class="detail-label">PARAMS</span>
          <code>{{ entry.config }}</code>
        </div>

        <div v-if="entry.prompt" class="prompt-block">
          <div class="detail-label">INSTRUCTION</div>
          <pre class="mono-block">{{ entry.prompt }}</pre>
        </div>

        <div v-if="entry.responseSummary" class="response-line">
          <span class="detail-label">RESULT</span>
          <span>{{ entry.responseSummary }}</span>
        </div>

        <div v-if="entry.error" class="error-line">
          <span class="detail-label">ERROR</span>
          <span>{{ entry.error }}</span>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.ai-console {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 40;
  background: var(--paper);
  border-top: 1px solid var(--rule-strong);
}

.console-bar {
  height: 38px;
  padding: 0 20px;
  background: var(--surface-tint);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  cursor: pointer;
  user-select: none;
  transition: background-color var(--transition);
}

.console-bar:hover {
  background: var(--cyclorama);
}

.bar-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.status-sq {
  width: 8px;
  height: 8px;
  background: var(--ink);
  flex-shrink: 0;
}

.status-sq.running {
  background: var(--signal);
  animation: pulseSq 0.9s ease-in-out infinite;
}

@keyframes pulseSq {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.28;
  }
}

.bar-title {
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  white-space: nowrap;
}

.bar-divider {
  color: var(--rule);
}

.bar-ticker {
  font-size: 11px;
  color: var(--ink-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.bar-right {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 11px;
  flex-shrink: 0;
}

.call-count {
  color: var(--ink-muted);
}

.bar-action {
  padding: 2px 8px;
  border: 1px solid var(--rule-strong);
  background: var(--paper);
  color: var(--ink);
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.bar-action:hover {
  background: var(--ink);
  color: var(--paper);
}

.toggle-hint {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--ink);
}

.console-body {
  height: 300px;
  overflow-y: auto;
  border-top: 1px solid var(--rule);
  background: var(--paper);
  padding: 14px 20px 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.empty-stream {
  font-size: 12px;
  color: var(--ink-muted);
  padding: 20px 0;
}

.stream-entry {
  border: 1px solid var(--rule);
  background: var(--surface-tint);
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.entry-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.entry-meta-left,
.entry-meta-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.entry-time,
.entry-dur,
.entry-endpoint {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 11px;
  color: var(--ink-muted);
}

.step-badge {
  padding: 2px 6px;
  background: var(--ink);
  color: var(--paper);
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.06em;
}

.entry-title {
  font-size: 12px;
  color: var(--ink);
}

.entry-model {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 11px;
  padding: 1px 6px;
  border: 1px solid var(--rule);
  background: var(--paper);
  color: var(--ink);
}

.state-badge {
  padding: 2px 6px;
  border: 1px solid var(--rule);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.05em;
}

.state-running {
  background: var(--paper);
  border-color: var(--ink);
  color: var(--ink);
}

.state-ok {
  background: var(--ok-bg);
  border-color: var(--ok-border);
  color: var(--ok-ink);
}

.state-blocked {
  background: var(--warn-bg);
  border-color: var(--warn-border);
  color: var(--warn-ink);
}

.state-error {
  background: var(--err-bg);
  border-color: var(--err-border);
  color: var(--err-ink);
}

.config-line,
.response-line,
.error-line {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: 12px;
  line-height: 1.45;
}

.config-line code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 11px;
  color: var(--ink-secondary);
  word-break: break-word;
}

.error-line {
  color: var(--err-ink);
}

.detail-label {
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.05em;
  color: var(--ink-muted);
  flex-shrink: 0;
}

.prompt-block {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.mono-block {
  margin: 0;
  padding: 8px 10px;
  border: 1px solid var(--rule);
  background: var(--paper);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 11px;
  line-height: 1.5;
  color: var(--ink);
  white-space: pre-wrap;
  word-break: break-word;
}

@media (max-width: 680px) {
  .console-bar {
    padding: 0 14px;
  }

  .bar-ticker,
  .bar-divider,
  .entry-endpoint {
    display: none;
  }
}
</style>
