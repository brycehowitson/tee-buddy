<script setup>
import { computed } from 'vue'
import ColorWall from './ColorWall.vue'

const props = defineProps({
  shirtColors: { type: Array, required: true },
  selectedColorId: { type: String, required: true },
  customHex: { type: String, default: '' },
  activeColor: { type: Object, required: true },
  templateName: { type: String, default: '' },
  inkColors: { type: Array, default: () => [] },
  hasSeparatedLayers: { type: Boolean, default: false },
  designPngBase64: { type: String, default: '' },
  meta: { type: Object, default: null },
  generating: { type: Boolean, default: false },
  separating: { type: Boolean, default: false },
  errorMessage: { type: String, default: '' },
})

const emit = defineEmits([
  'select-color',
  'update:customHex',
  'enter-refine',
  'edit-brief',
  'regenerate',
  'download-artwork',
  'download-preview',
])

const busy = computed(() => props.generating || props.separating)

const refineCtaLabel = computed(() => {
  if (props.separating) return 'Separating Inks via NB3...'
  if (props.hasSeparatedLayers) return 'Continue to Refine →'
  if (props.inkColors.length > 1) {
    return `Separate ${props.inkColors.length} Ink Layers & Refine →`
  }
  return 'Refine & Recolor Ink →'
})

const refineSubtext = computed(() => {
  if (props.inkColors.length > 1) {
    return `Split artwork into ${props.inkColors.length} isolated RGBA ink plates via Nano Banana 3 so you can toggle or recolor each ink.`
  }
  return 'Move into Refine to fine-tune placement or recolor this ink plate via Nano Banana 3.'
})
</script>

<template>
  <aside class="preview-panel">
    <div class="panel-block">
      <ColorWall
        :shirt-colors="shirtColors"
        :selected-color-id="selectedColorId"
        :custom-hex="customHex"
        :active-hex="activeColor.hex"
        subtitle="Instant colorway inspection"
        @select-color="emit('select-color', $event)"
        @update:custom-hex="emit('update:customHex', $event)"
      />
    </div>

    <div class="panel-block">
      <div class="block-head">
        <h2>Spot Ink Proof</h2>
        <span class="spec-meta">{{ templateName || 'Custom Print' }}</span>
      </div>

      <div class="proof-strip tabular">
        <span class="proof-chip">
          <span class="swatch-sq" :style="{ backgroundColor: activeColor.hex }" />
          <span>Ground · {{ activeColor.hex.toUpperCase() }}</span>
        </span>
        <span
          v-for="(hex, idx) in inkColors"
          :key="`${idx}-${hex}`"
          class="proof-chip"
        >
          <span class="swatch-sq" :style="{ backgroundColor: hex }" />
          <span>Ink {{ idx + 1 }} · {{ hex.toUpperCase() }}</span>
        </span>
      </div>
    </div>

    <div class="panel-block refine-block">
      <div class="block-head">
        <h2>Ink Layers &amp; Recolor</h2>
        <span class="spec-meta">Nano Banana 3</span>
      </div>

      <p class="refine-copy">{{ refineSubtext }}</p>

      <button
        type="button"
        class="btn btn-primary full-btn"
        :disabled="!designPngBase64 || busy"
        @click="emit('enter-refine')"
      >
        {{ refineCtaLabel }}
      </button>

      <div v-if="errorMessage" class="error-box" role="alert">
        {{ errorMessage }}
      </div>
    </div>

    <div class="panel-block">
      <div class="block-head">
        <h2>Quick Export</h2>
        <span v-if="meta?.width" class="spec-meta tabular">
          {{ meta.width }}×{{ meta.height }} RGBA
        </span>
      </div>

      <div class="export-stack">
        <button
          type="button"
          class="btn btn-secondary"
          :disabled="!designPngBase64 || busy"
          @click="emit('download-preview')"
        >
          Download Shirt Preview
        </button>
        <button
          type="button"
          class="btn btn-secondary"
          :disabled="!designPngBase64 || busy"
          @click="emit('download-artwork')"
        >
          Download Artwork PNG
        </button>
      </div>
    </div>

    <div class="panel-block brief-footer">
      <div class="nav-actions">
        <button
          type="button"
          class="btn btn-secondary btn-sm"
          :disabled="busy"
          @click="emit('edit-brief')"
        >
          ← Edit Brief
        </button>
        <button
          type="button"
          class="btn btn-secondary btn-sm"
          :disabled="busy"
          @click="emit('regenerate')"
        >
          {{ generating ? 'Regenerating...' : 'Regenerate' }}
        </button>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.preview-panel {
  display: flex;
  flex-direction: column;
  background: var(--paper);
}

.panel-block {
  padding: 20px 24px;
  border-bottom: 1px solid var(--rule);
}

.panel-block:last-child {
  border-bottom: none;
}

.block-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 12px;
}

.block-head h2 {
  margin: 0;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--ink);
}

.spec-meta {
  font-size: 11px;
  color: var(--ink-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.proof-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.proof-chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 5px 10px;
  border: 1px solid var(--rule);
  background: var(--surface-tint);
  font-size: 11px;
  color: var(--ink);
}

.swatch-sq {
  width: 12px;
  height: 12px;
  border: 1px solid rgba(0, 0, 0, 0.25);
  flex-shrink: 0;
}

.refine-block {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.refine-copy {
  margin: 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--ink-secondary);
}

.full-btn {
  width: 100%;
}

.export-stack {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.brief-footer {
  background: var(--surface-tint);
}

.nav-actions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.error-box {
  padding: 10px 12px;
  border: 1px solid var(--err-border);
  background: var(--err-bg);
  color: var(--err-ink);
  font-size: 12px;
}
</style>
