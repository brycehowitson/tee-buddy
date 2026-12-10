<script setup>
import { computed } from 'vue'

const props = defineProps({
  topic: { type: String, required: true },
  shirtText: { type: String, required: true },
  artNotes: { type: String, required: true },
  imageSize: { type: String, default: '1K' },
  maxInkColors: { type: Number, default: 0 },
  inkColors: { type: Array, default: () => ['#f7f7f5', '#c81e1e', '#e8b923'] },
  shirtColor: { type: Object, default: () => ({ name: 'Black', hex: '#161616' }) },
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
  'update:maxInkColors',
  'update:inkColors',
  'validate',
  'generate',
  'apply-suggestion',
])

const textWordCount = computed(() => {
  return props.shirtText.trim() ? props.shirtText.trim().split(/\s+/).length : 0
})

function updateInkColor(index, hex) {
  const next = [...props.inkColors]
  next[index] = hex
  emit('update:inkColors', next)
}
</script>

<template>
  <section class="spec-section">
    <div class="section-head">
      <h2>Artwork Brief</h2>
      <span class="head-note">Pre-flight checked before print</span>
    </div>

    <div class="form-stack">
      <label class="field">
        <span class="label-row">
          <span>Subject &amp; Scene</span>
          <span class="sub">Describe concrete imagery</span>
        </span>
        <textarea
          rows="3"
          :value="topic"
          placeholder="e.g., A determined raccoon holding a wrench inside a vintage crest"
          @input="emit('update:topic', $event.target.value)"
        />
      </label>

      <div class="two-col-fields">
        <label class="field">
          <span class="label-row">
            <span>Shirt Text</span>
            <span class="sub tabular" :class="{ warn: textWordCount > 6 }">
              {{ textWordCount }}/6 words
            </span>
          </span>
          <input
            type="text"
            :value="shirtText"
            placeholder="Optional — e.g., MIDNIGHT GARAGE"
            @input="emit('update:shirtText', $event.target.value)"
          />
        </label>

        <label class="field">
          <span class="label-row">
            <span>Art Notes</span>
            <span class="sub">Optional</span>
          </span>
          <input
            type="text"
            :value="artNotes"
            placeholder="e.g., bold outline, distressed"
            @input="emit('update:artNotes', $event.target.value)"
          />
        </label>
      </div>

      <div class="field">
        <span class="label-row">
          <span>Screen Print Inks</span>
          <span class="sub">Garment color used as negative space</span>
        </span>
        <div class="segmented-bar">
          <button
            v-for="opt in [
              { label: 'Full Color', value: 0 },
              { label: '1 Ink', value: 1 },
              { label: '2 Inks', value: 2 },
              { label: '3 Inks', value: 3 },
            ]"
            :key="opt.value"
            type="button"
            class="seg-btn"
            :class="{ active: maxInkColors === opt.value }"
            @click="emit('update:maxInkColors', opt.value)"
          >
            {{ opt.label }}
          </button>
        </div>

        <div class="ink-strip">
          <span class="base-chip" title="Passed to the model as transparent negative space">
            <span class="swatch-sq" :style="{ backgroundColor: shirtColor.hex }" />
            <span>Ground: <strong>{{ shirtColor.name }}</strong></span>
          </span>

          <template v-if="maxInkColors > 0">
            <label
              v-for="idx in maxInkColors"
              :key="idx"
              class="ink-chip"
              :title="`Select Ink ${idx}`"
            >
              <input
                type="color"
                :value="inkColors[idx - 1] || '#ffffff'"
                @input="updateInkColor(idx - 1, $event.target.value)"
              />
              <span>Ink {{ idx }}</span>
            </label>
          </template>
        </div>
      </div>

      <div class="field">
        <span class="label-row">
          <span>Print Resolution</span>
          <span class="sub">1K draft · 2K–4K production</span>
        </span>
        <div class="segmented-bar">
          <button
            v-for="sz in ['1K', '2K', '4K']"
            :key="sz"
            type="button"
            class="seg-btn tabular"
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
          {{ validating ? 'Checking...' : 'Check Prompt' }}
        </button>

        <button
          type="button"
          class="btn btn-primary"
          :disabled="validating || generating"
          @click="emit('generate')"
        >
          {{ generating ? 'Generating Artwork...' : 'Generate Artwork' }}
        </button>
      </div>

      <div
        v-if="validation"
        class="verdict-box"
        :class="validation.approved ? 'verdict-ok' : 'verdict-warn'"
        role="status"
      >
        <div class="verdict-top">
          <strong>
            {{ validation.approved ? 'Ready to Print' : 'Needs Revision Before Print' }}
          </strong>
          <span class="tabular verdict-score">{{ validation.score }}/10</span>
        </div>
        <p class="verdict-reason">{{ validation.reasoning }}</p>

        <div v-if="validation.checks && Object.keys(validation.checks).length" class="metrics-row tabular">
          <span v-for="(prob, key) in validation.checks" :key="key" class="metric-item">
            {{ key.replace(/_/g, ' ') }}: <strong>{{ Math.round(prob * 100) }}%</strong>
          </span>
        </div>

        <ul v-if="validation.issues?.length" class="issue-list">
          <li v-for="(issue, i) in validation.issues" :key="i">{{ issue }}</li>
        </ul>

        <div
          v-if="!validation.approved && (validation.suggested_topic || validation.suggested_text)"
          class="suggestion-block"
        >
          <div v-if="validation.suggested_topic" class="suggestion-line">
            <strong>Suggested subject:</strong> {{ validation.suggested_topic }}
          </div>
          <div v-if="validation.suggested_text" class="suggestion-line">
            <strong>Suggested text:</strong> {{ validation.suggested_text }}
          </div>
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            style="margin-top: 10px"
            @click="emit('apply-suggestion')"
          >
            Apply Suggestion
          </button>
        </div>
      </div>

      <div v-if="errorMessage" class="error-box" role="alert">
        {{ errorMessage }}
      </div>
    </div>
  </section>
</template>

<style scoped>
.spec-section {
  padding: 24px 28px 28px;
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 16px;
}

.section-head h2 {
  margin: 0;
  font-size: 13px;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--ink);
}

.head-note {
  font-size: 11px;
  color: var(--ink-muted);
}

.form-stack {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.two-col-fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

@media (max-width: 560px) {
  .two-col-fields {
    grid-template-columns: 1fr;
  }
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.label-row {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.02em;
  color: var(--ink);
}

.sub {
  font-size: 11px;
  font-weight: 400;
  color: var(--ink-muted);
}

.sub.warn {
  color: var(--signal);
  font-weight: 600;
}

input[type='text'],
textarea {
  width: 100%;
  background: var(--paper);
  border: 1px solid var(--rule-strong);
  border-radius: 0;
  color: var(--ink);
  padding: 10px 12px;
  font-size: 14px;
  line-height: 1.4;
  resize: vertical;
  transition: background-color var(--transition);
}

input[type='text']::placeholder,
textarea::placeholder {
  color: var(--ink-muted);
}

input[type='text']:focus,
textarea:focus {
  background: var(--surface-tint);
}

.segmented-bar {
  display: flex;
  border: 1px solid var(--rule-strong);
}

.seg-btn {
  flex: 1;
  padding: 9px 10px;
  border: none;
  border-right: 1px solid var(--rule-strong);
  background: var(--paper);
  color: var(--ink);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  transition: background-color var(--transition), color var(--transition);
}

.seg-btn:last-child {
  border-right: none;
}

.seg-btn:hover:not(.active) {
  background: var(--surface-tint);
}

.seg-btn.active {
  background: var(--ink);
  color: var(--paper);
}

.ink-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 6px;
}

.base-chip,
.ink-chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 5px 10px;
  border: 1px solid var(--rule);
  background: var(--surface-tint);
  font-size: 11px;
  color: var(--ink-secondary);
}

.base-chip strong {
  color: var(--ink);
}

.swatch-sq {
  width: 12px;
  height: 12px;
  border: 1px solid rgba(0, 0, 0, 0.25);
  flex-shrink: 0;
}

.ink-chip {
  cursor: pointer;
  border-color: var(--rule-strong);
  background: var(--paper);
  color: var(--ink);
  font-weight: 600;
}

.ink-chip input[type='color'] {
  width: 16px;
  height: 16px;
  padding: 0;
  border: 1px solid var(--rule-strong);
  background: transparent;
  cursor: pointer;
}

.actions {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 10px;
  padding-top: 4px;
}

@media (max-width: 480px) {
  .actions {
    grid-template-columns: 1fr;
  }
}

.verdict-box {
  padding: 14px 16px;
  border: 1px solid;
  font-size: 13px;
}

.verdict-ok {
  background: var(--ok-bg);
  border-color: var(--ok-border);
  color: var(--ok-ink);
}

.verdict-warn {
  background: var(--warn-bg);
  border-color: var(--warn-border);
  color: var(--warn-ink);
}

.verdict-top {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 4px;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.verdict-score {
  font-weight: 800;
}

.verdict-reason {
  margin: 0;
  font-size: 13px;
}

.metrics-row {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid rgba(0, 0, 0, 0.12);
  font-size: 11px;
  text-transform: capitalize;
}

.issue-list {
  margin: 8px 0 0;
  padding-left: 18px;
  font-size: 12px;
}

.suggestion-block {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid rgba(0, 0, 0, 0.14);
  font-size: 12px;
}

.suggestion-line + .suggestion-line {
  margin-top: 4px;
}

.error-box {
  padding: 12px 14px;
  border: 1px solid var(--err-border);
  background: var(--err-bg);
  color: var(--err-ink);
  font-size: 13px;
}
</style>
