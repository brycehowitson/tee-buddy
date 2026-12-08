<script setup>
import { computed } from 'vue'

const props = defineProps({
  topic: { type: String, required: true },
  shirtText: { type: String, required: true },
  artNotes: { type: String, required: true },
  imageSize: { type: String, default: '1K' },
  validating: { type: Boolean, default: false },
  generating: { type: Boolean, default: false },
  validation: { type: Object, default: null },
  errorMessage: { type: String, default: '' },
})

const emit = defineEmits([
  'update:topic',
  'update:shirtText',
  'update:artNotes',
  'update:imageSize',
  'validate',
  'generate',
  'apply-suggestion',
])

const textWordCount = computed(() => {
  return props.shirtText.trim() ? props.shirtText.trim().split(/\s+/).length : 0
})
</script>

<template>
  <section class="panel">
    <div class="panel-title">
      <span>2. Describe Your Design</span>
      <span class="gate-tag">Deterministic + Gemini Decision 1</span>
    </div>

    <div class="form-stack">
      <label class="field">
        <span class="label-row">
          <span>Topic / Visual Scene</span>
          <span class="sub">Be concrete (subject, action, details)</span>
        </span>
        <textarea
          rows="3"
          :value="topic"
          placeholder="e.g., A determined raccoon holding a wrench inside a glowing vintage badge"
          @input="emit('update:topic', $event.target.value)"
        />
      </label>

      <label class="field">
        <span class="label-row">
          <span>Shirt Text (Optional)</span>
          <span class="sub" :class="{ warn: textWordCount > 6 }">
            {{ textWordCount }} / 6 words recommended
          </span>
        </span>
        <input
          type="text"
          :value="shirtText"
          placeholder="e.g., MIDNIGHT GARAGE"
          @input="emit('update:shirtText', $event.target.value)"
        />
      </label>

      <label class="field">
        <span class="label-row">
          <span>Extra Art Notes (Optional)</span>
          <span class="sub">Colors, mood, or layout tweaks</span>
        </span>
        <input
          type="text"
          :value="artNotes"
          placeholder="e.g., warm amber highlights, centered emblem"
          @input="emit('update:artNotes', $event.target.value)"
        />
      </label>

      <div class="field">
        <span class="label-row">
          <span>Output Resolution (Nano Banana 3)</span>
          <span class="sub">1K is fastest/cheapest · 2K/4K for print</span>
        </span>
        <div class="size-pills">
          <button
            v-for="sz in ['1K', '2K', '4K']"
            :key="sz"
            type="button"
            class="size-pill"
            :class="{ active: imageSize === sz }"
            @click="emit('update:imageSize', sz)"
          >
            {{ sz }}
          </button>
        </div>
      </div>

      <div class="actions">
        <button
          type="button"
          class="btn btn-secondary"
          :disabled="validating || generating"
          @click="emit('validate')"
        >
          {{ validating ? 'Checking...' : 'Check Prompt First' }}
        </button>

        <button
          type="button"
          class="btn btn-primary"
          :disabled="validating || generating"
          @click="emit('generate')"
        >
          {{ generating ? 'Generating RGBA Design...' : 'Generate Shirt Design' }}
        </button>
      </div>

      <!-- Flash-Lite Decision Gate Feedback -->
      <div
        v-if="validation"
        class="gate-box"
        :class="validation.approved ? 'gate-pass' : 'gate-block'"
      >
        <div class="gate-header">
          <strong>
            {{ validation.approved ? 'Prompt Approved' : 'Blocked Before Image Gen (Credits Saved)' }}
          </strong>
          <span class="score">Score: {{ validation.score }}/10</span>
        </div>
        <p class="gate-reason">{{ validation.reasoning }}</p>

        <div v-if="validation.checks && Object.keys(validation.checks).length" class="checks-row">
          <span v-for="(prob, key) in validation.checks" :key="key" class="check-chip">
            {{ key.replace(/_/g, ' ') }}: <strong>{{ Math.round(prob * 100) }}%</strong>
          </span>
        </div>

        <ul v-if="validation.issues?.length" class="issue-list">
          <li v-for="(issue, i) in validation.issues" :key="i">{{ issue }}</li>
        </ul>

        <div
          v-if="!validation.approved && (validation.suggested_topic || validation.suggested_text)"
          class="suggestion-box"
        >
          <div class="suggestion-label">AI Suggestion:</div>
          <div v-if="validation.suggested_topic" class="suggestion-line">
            <strong>Topic:</strong> {{ validation.suggested_topic }}
          </div>
          <div v-if="validation.suggested_text" class="suggestion-line">
            <strong>Text:</strong> {{ validation.suggested_text }}
          </div>
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            style="margin-top: 8px"
            @click="emit('apply-suggestion')"
          >
            Apply Suggestion
          </button>
        </div>
      </div>

      <div v-if="errorMessage" class="error-box">
        {{ errorMessage }}
      </div>
    </div>
  </section>
</template>

<style scoped>
.gate-tag {
  font-size: 11px;
  font-weight: 500;
  color: #a5b4fc;
  background: rgba(99, 102, 241, 0.14);
  padding: 3px 8px;
  border-radius: 999px;
}

.form-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.label-row {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
  font-weight: 500;
}

.sub {
  font-size: 11px;
  color: var(--muted);
  font-weight: 400;
}

.sub.warn {
  color: var(--warn);
}

input,
textarea {
  width: 100%;
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: 9px;
  color: var(--text);
  padding: 10px 12px;
  font-size: 14px;
  resize: vertical;
}

input:focus,
textarea:focus {
  outline: none;
  border-color: var(--accent);
}

.actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.actions .btn-primary {
  flex: 1;
}

.size-pills {
  display: flex;
  gap: 8px;
}

.size-pill {
  flex: 1;
  padding: 7px 10px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--surface-2);
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
}

.size-pill.active {
  border-color: var(--accent);
  color: var(--text);
  background: rgba(99, 102, 241, 0.18);
}

.gate-box {
  padding: 14px;
  border-radius: 10px;
  border: 1px solid;
  font-size: 13px;
}

.gate-pass {
  background: rgba(34, 197, 94, 0.08);
  border-color: rgba(34, 197, 94, 0.35);
}

.gate-block {
  background: rgba(245, 158, 11, 0.08);
  border-color: rgba(245, 158, 11, 0.4);
}

.gate-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
}

.score {
  font-size: 12px;
  color: var(--muted);
}

.gate-reason {
  margin: 0;
  color: var(--muted);
}

.checks-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.check-chip {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.06);
  color: var(--muted);
  text-transform: capitalize;
}

.check-chip strong {
  color: var(--text);
}

.issue-list {
  margin: 8px 0 0;
  padding-left: 18px;
  color: #fde68a;
}

.suggestion-box {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px dashed rgba(255, 255, 255, 0.14);
}

.suggestion-label {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--muted);
  margin-bottom: 4px;
}

.suggestion-line {
  font-size: 12px;
}

.error-box {
  padding: 12px;
  border-radius: 9px;
  background: rgba(239, 68, 68, 0.12);
  border: 1px solid rgba(239, 68, 68, 0.4);
  color: #fecaca;
  font-size: 13px;
}
</style>
