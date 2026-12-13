<script setup>
import { computed, nextTick, ref, watch } from 'vue'

const props = defineProps({
  topic: { type: String, required: true },
  shirtText: { type: String, required: true },
  artNotes: { type: String, required: true },
  maxInkColors: { type: Number, default: 2 },
  inkColors: { type: Array, default: () => ['#f7f7f5', '#c81e1e', '#e8b923'] },
  shirtColor: { type: Object, default: () => ({ name: 'Black', hex: '#161616' }) },
  validating: { type: Boolean, default: false },
  generating: { type: Boolean, default: false },
  validation: { type: Object, default: null },
  validationCheckId: { type: Number, default: 0 },
  errorMessage: { type: String, default: '' },
})

const emit = defineEmits([
  'update:topic',
  'update:shirtText',
  'update:artNotes',
  'update:maxInkColors',
  'update:inkColors',
  'validate',
  'generate',
  'apply-suggestion',
])

const verdictDialogRef = ref(null)

const textWordCount = computed(() => {
  return props.shirtText.trim() ? props.shirtText.trim().split(/\s+/).length : 0
})

function hexToLab(hex) {
  const clean = (hex || '').replace('#', '')
  if (clean.length !== 6) return null
  const [r, g, b] = [0, 2, 4].map((i) => {
    const v = parseInt(clean.slice(i, i + 2), 16) / 255
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  })
  const x = (r * 0.4124 + g * 0.3576 + b * 0.1805) / 0.95047
  const y = r * 0.2126 + g * 0.7152 + b * 0.0722
  const z = (r * 0.0193 + g * 0.1192 + b * 0.9505) / 1.08883
  const f = (t) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116)
  const fx = f(x)
  const fy = f(y)
  const fz = f(z)
  return [116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)]
}

function deltaE(hexA, hexB) {
  const labA = hexToLab(hexA)
  const labB = hexToLab(hexB)
  if (!labA || !labB) return Infinity
  return Math.hypot(labA[0] - labB[0], labA[1] - labB[1], labA[2] - labB[2])
}

const inkWarnings = computed(() => {
  const warnings = []
  const seen = new Set()
  for (let i = 0; i < props.maxInkColors; i++) {
    const raw = (props.inkColors[i] || '#ffffff').toUpperCase()
    if (seen.has(raw)) {
      warnings.push(`Duplicate ink color (${raw}) will merge into a single screen plate.`)
    } else {
      seen.add(raw)
    }
    if (props.shirtColor?.hex && deltaE(raw, props.shirtColor.hex) < 10) {
      warnings.push(
        `Ink ${i + 1} (${raw}) nearly matches the ${props.shirtColor.name} garment ground and will be hard to see.`
      )
    }
  }
  return warnings
})

function updateInkColor(index, hex) {
  const next = [...props.inkColors]
  next[index] = hex
  emit('update:inkColors', next)
}

// Prompt check must gate generation before spending Nano Banana 3 image tokens;
// opens the decision verdict in the browser Top Layer via native <dialog>.showModal().
async function openVerdictDialog() {
  await nextTick()
  if (verdictDialogRef.value && !verdictDialogRef.value.open) {
    verdictDialogRef.value.showModal()
  }
}

function closeVerdictDialog() {
  if (verdictDialogRef.value?.open) {
    verdictDialogRef.value.close()
  }
}

function onBackdropClick(event) {
  if (event.target === verdictDialogRef.value) {
    closeVerdictDialog()
  }
}

function handleModalGenerate() {
  closeVerdictDialog()
  emit('generate')
}

function handleModalApplySuggestion() {
  closeVerdictDialog()
  emit('apply-suggestion')
}

watch(
  () => props.validationCheckId,
  () => {
    if (props.validation) {
      openVerdictDialog()
    }
  }
)

watch(
  () => props.validation,
  (val) => {
    if (!val) {
      closeVerdictDialog()
    }
  }
)
</script>

<template>
  <section class="spec-section">
    <div class="section-head">
      <h2>Artwork Brief</h2>
      <span class="head-note">Drafts at 1K · Upscaled at Export</span>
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

          <label
            v-for="idx in maxInkColors"
            :key="idx"
            class="ink-chip tabular"
            :title="`Select Ink ${idx} (${(inkColors[idx - 1] || '#ffffff').toUpperCase()})`"
          >
            <input
              type="color"
              :value="inkColors[idx - 1] || '#ffffff'"
              @input="updateInkColor(idx - 1, $event.target.value)"
            />
            <span>Ink {{ idx }} · {{ (inkColors[idx - 1] || '#ffffff').toUpperCase() }}</span>
          </label>
        </div>

        <p v-for="(warn, wIdx) in inkWarnings" :key="wIdx" class="ink-warning">
          {{ warn }}
        </p>
      </div>

      <div class="actions">
        <button
          type="button"
          class="btn btn-primary check-it-btn"
          :disabled="validating || generating"
          @click="emit('validate')"
        >
          {{ validating ? 'Checking...' : generating ? 'Generating Artwork...' : 'Check It' }}
        </button>
      </div>

      <div v-if="errorMessage" class="error-box" role="alert">
        {{ errorMessage }}
      </div>
    </div>

    <dialog
      ref="verdictDialogRef"
      class="verdict-dialog"
      aria-labelledby="verdict-dialog-title"
      @click="onBackdropClick"
    >
      <div v-if="validation" class="dialog-sheet">
        <div
          class="dialog-head"
          :class="validation.approved ? 'verdict-ok' : 'verdict-warn'"
        >
          <strong id="verdict-dialog-title">
            {{ validation.approved ? 'Ready to Print' : 'Needs Revision' }}
          </strong>
          <span class="tabular verdict-score">{{ validation.score }}/10</span>
        </div>

        <div class="dialog-body">
          <p class="verdict-reason">{{ validation.reasoning }}</p>

          <div
            v-if="validation.checks && Object.keys(validation.checks).length"
            class="metrics-row tabular"
          >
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
              @click="handleModalApplySuggestion"
            >
              Apply Suggestion
            </button>
          </div>
        </div>

        <div class="dialog-actions">
          <button
            v-if="validation.approved"
            type="button"
            class="btn btn-secondary"
            @click="closeVerdictDialog"
          >
            Revise Prompts
          </button>
          <button
            v-if="validation.approved"
            type="button"
            class="btn btn-primary"
            :disabled="generating"
            @click="handleModalGenerate"
          >
            Generate
          </button>
          <button
            v-else
            type="button"
            class="btn btn-primary"
            @click="closeVerdictDialog"
          >
            Revise Prompts
          </button>
        </div>
      </div>
    </dialog>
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

.ink-warning {
  margin: 4px 0 0;
  padding: 6px 10px;
  border: 1px solid var(--warn-border);
  background: var(--warn-bg);
  color: var(--warn-ink);
  font-size: 11px;
  line-height: 1.4;
}

.actions {
  padding-top: 4px;
}

.check-it-btn {
  width: 100%;
}

/* Native HTML <dialog> + CSS overlay Top Layer transition (no custom modal backdrop) */
.verdict-dialog {
  margin: auto;
  padding: 0;
  width: calc(100vw - 32px);
  max-width: 480px;
  border: 1px solid var(--rule-strong);
  border-radius: 0;
  background: var(--paper);
  color: var(--ink);
  opacity: 0;
  transform: translateY(6px);
  transition:
    opacity var(--transition),
    transform var(--transition),
    overlay 150ms allow-discrete,
    display 150ms allow-discrete;
}

.verdict-dialog[open] {
  opacity: 1;
  transform: translateY(0);
}

@starting-style {
  .verdict-dialog[open] {
    opacity: 0;
    transform: translateY(6px);
  }
}

.verdict-dialog::backdrop {
  background: rgba(10, 10, 10, 0);
  transition:
    background-color var(--transition),
    overlay 150ms allow-discrete,
    display 150ms allow-discrete;
}

.verdict-dialog[open]::backdrop {
  background: rgba(10, 10, 10, 0.36);
}

@starting-style {
  .verdict-dialog[open]::backdrop {
    background: rgba(10, 10, 10, 0);
  }
}

.dialog-sheet {
  display: flex;
  flex-direction: column;
}

.dialog-head {
  padding: 14px 20px;
  border-bottom: 1px solid var(--rule);
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.verdict-ok {
  background: var(--ok-bg);
  border-bottom-color: var(--ok-border);
  color: var(--ok-ink);
}

.verdict-warn {
  background: var(--warn-bg);
  border-bottom-color: var(--warn-border);
  color: var(--warn-ink);
}

.verdict-score {
  font-weight: 800;
}

.dialog-body {
  padding: 18px 20px;
  font-size: 13px;
}

.verdict-reason {
  margin: 0;
  font-size: 13px;
  line-height: 1.45;
}

.metrics-row {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--rule);
  font-size: 11px;
  text-transform: capitalize;
  color: var(--ink-secondary);
}

.issue-list {
  margin: 10px 0 0;
  padding-left: 18px;
  font-size: 12px;
}

.suggestion-block {
  margin-top: 12px;
  padding: 10px 12px;
  border: 1px solid var(--rule);
  background: var(--surface-tint);
  font-size: 12px;
}

.suggestion-line + .suggestion-line {
  margin-top: 4px;
}

.dialog-actions {
  padding: 14px 20px 18px;
  border-top: 1px solid var(--rule);
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

.error-box {
  padding: 12px 14px;
  border: 1px solid var(--err-border);
  background: var(--err-bg);
  color: var(--err-ink);
  font-size: 13px;
}
</style>
