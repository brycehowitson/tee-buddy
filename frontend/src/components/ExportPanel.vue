<script setup>
import { computed } from 'vue'

const props = defineProps({
  activeColor: { type: Object, required: true },
  templateName: { type: String, default: '' },
  visibleLayers: { type: Array, default: () => [] },
  exportResolution: { type: String, default: '4K' },
  upscaledExport: { type: Object, default: null },
  exporting: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
  errorMessage: { type: String, default: '' },
})

const emit = defineEmits([
  'update:exportResolution',
  'upscale',
  'download-preview',
  'download-layer',
  'back-refine',
  'edit-brief',
])

const methodLabel = computed(() => {
  const m = props.upscaledExport?.upscale_method
  if (m === 'nb3_upscale') return 'NB3 Upscale'
  if (m === 'mixed') return 'NB3 + Lanczos'
  if (m === 'lanczos_fallback') return 'Lanczos Upscale'
  return ''
})
</script>

<template>
  <aside class="export-panel">
    <div class="panel-block">
      <div class="block-head">
        <h2>Upscale Ink Layers</h2>
        <span v-if="upscaledExport" class="spec-meta tabular">
          {{ upscaledExport.width }}×{{ upscaledExport.height }} · {{ methodLabel }}
        </span>
        <span v-else class="spec-meta">Nano Banana 3</span>
      </div>

      <div class="field-stack">
        <div class="field">
          <span class="label-row">
            <span>Target Resolution</span>
            <span class="sub">{{ templateName || 'Custom Print' }}</span>
          </span>
          <div class="segmented-bar">
            <button
              v-for="opt in [
                { label: '2K (2048px)', value: '2K' },
                { label: '4K (4096px)', value: '4K' },
              ]"
              :key="opt.value"
              type="button"
              class="seg-btn tabular"
              :class="{ active: exportResolution === opt.value }"
              :disabled="busy"
              @click="emit('update:exportResolution', opt.value)"
            >
              {{ opt.label }}
            </button>
          </div>
        </div>

        <p v-if="upscaledExport?.note" class="package-note">{{ upscaledExport.note }}</p>

        <button
          type="button"
          class="btn full-btn"
          :class="upscaledExport && !upscaledExport.partial ? 'btn-secondary' : 'btn-primary'"
          :disabled="!visibleLayers.length || busy"
          @click="emit('upscale')"
        >
          {{
            exporting
              ? 'Upscaling via NB3...'
              : upscaledExport?.partial
                ? 'Retry Remaining Layers (NB3)'
                : upscaledExport
                  ? 'Re-Upscale Layers (NB3)'
                  : 'Upscale Ink Layers (NB3)'
          }}
        </button>

        <div v-if="errorMessage" class="error-box" role="alert">
          {{ errorMessage }}
        </div>
      </div>
    </div>

    <div class="panel-block">
      <div class="block-head">
        <h2>Downloads</h2>
        <span class="spec-meta tabular">{{ visibleLayers.length }} {{ visibleLayers.length === 1 ? 'ink' : 'inks' }}</span>
      </div>

      <div class="downloads-stack">
        <button
          type="button"
          class="btn btn-primary full-btn"
          :disabled="busy"
          @click="emit('download-preview')"
        >
          Download Shirt Preview (.png)
        </button>

        <div class="ink-section">
          <div class="file-group-label">Separate Ink Colors (Transparent PNG)</div>

          <p v-if="!upscaledExport?.layers?.length" class="upscale-hint">
            Upscale above to download high-res separate ink PNGs.
          </p>

          <div v-else class="ink-files-list">
            <button
              v-for="layer in upscaledExport.layers"
              :key="`ink-dl-${layer.index}`"
              type="button"
              class="file-btn tabular"
              @click="emit('download-layer', layer)"
            >
              <span class="file-with-swatch">
                <span class="swatch-sq" :style="{ backgroundColor: layer.hex }" />
                <strong>{{ layer.label }}</strong>
                <span class="hex-readout">{{ layer.hex }}</span>
              </span>
              <span class="file-act">Save PNG</span>
            </button>
          </div>
        </div>
      </div>
    </div>

    <div class="panel-block brief-footer">
      <div class="garment-summary tabular">
        <span class="brief-label">Garment Ground</span>
        <span class="garment-val">
          <span class="swatch-sq" :style="{ backgroundColor: activeColor.hex }" />
          <span>{{ activeColor.name }}</span>
        </span>
      </div>

      <div class="nav-actions">
        <button
          type="button"
          class="btn btn-secondary btn-sm"
          :disabled="busy"
          @click="emit('back-refine')"
        >
          ← Back to Refine
        </button>
        <button
          type="button"
          class="btn btn-secondary btn-sm"
          :disabled="busy"
          @click="emit('edit-brief')"
        >
          ← Edit Brief
        </button>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.export-panel {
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

.field-stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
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
  color: var(--ink);
}

.sub {
  font-size: 11px;
  font-weight: 400;
  color: var(--ink-muted);
}

.segmented-bar {
  display: flex;
  border: 1px solid var(--rule-strong);
}

.seg-btn {
  flex: 1;
  padding: 8px 10px;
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

.seg-btn:hover:not(.active):not(:disabled) {
  background: var(--surface-tint);
}

.seg-btn.active {
  background: var(--ink);
  color: var(--paper);
}

.seg-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.package-note,
.upscale-hint {
  margin: 0;
  font-size: 11px;
  line-height: 1.45;
  color: var(--ink-muted);
}

.full-btn {
  width: 100%;
}

.downloads-stack {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.ink-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.file-group-label {
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-muted);
}

.ink-files-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.file-btn {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border: 1px solid var(--rule);
  background: var(--paper);
  color: var(--ink);
  font-size: 11px;
  text-align: left;
  transition: background-color var(--transition), border-color var(--transition);
}

.file-btn:hover {
  background: var(--surface-tint);
  border-color: var(--rule-strong);
}

.file-with-swatch {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.swatch-sq {
  width: 11px;
  height: 11px;
  border: 1px solid rgba(0, 0, 0, 0.28);
  flex-shrink: 0;
}

.hex-readout {
  color: var(--ink-muted);
}

.file-act {
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-secondary);
  flex-shrink: 0;
}

.brief-footer {
  display: flex;
  flex-direction: column;
  gap: 12px;
  background: var(--surface-tint);
}

.garment-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
}

.brief-label {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-muted);
}

.garment-val {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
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
