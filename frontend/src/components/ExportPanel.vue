<script setup>
import { computed } from 'vue'

const props = defineProps({
  activeColor: { type: Object, required: true },
  templateName: { type: String, default: '' },
  visibleLayers: { type: Array, default: () => [] },
  designScale: { type: Number, default: 72 },
  exportResolution: { type: String, default: '4K' },
  includeRegMarks: { type: Boolean, default: true },
  exportPackage: { type: Object, default: null },
  exporting: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
  errorMessage: { type: String, default: '' },
})

const emit = defineEmits([
  'update:exportResolution',
  'update:includeRegMarks',
  'build-export',
  'download-zip',
  'download-file',
  'download-spec',
  'back-refine',
  'edit-brief',
])

function checkDarkHex(hex) {
  const clean = (hex || '').replace('#', '')
  if (clean.length !== 6) return false
  const r = parseInt(clean.slice(0, 2), 16)
  const g = parseInt(clean.slice(2, 4), 16)
  const b = parseInt(clean.slice(4, 6), 16)
  return 0.299 * r + 0.587 * g + 0.114 * b < 130
}

const recommendUnderbase = computed(() => {
  if (props.exportPackage) return props.exportPackage.recommend_underbase
  return checkDarkHex(props.activeColor?.hex)
})

const estimatedWidthInches = computed(() => {
  if (props.exportPackage) return props.exportPackage.estimated_print_width_inches.toFixed(1)
  return (11.0 * (props.designScale / 72.0)).toFixed(1)
})

const methodLabel = computed(() => {
  const m = props.exportPackage?.upscale_method
  if (m === 'nb3_upscale') return 'NB3 Upscale'
  if (m === 'mixed') return 'NB3 + Lanczos'
  if (m === 'lanczos_fallback') return '300 DPI Lanczos'
  return ''
})

function basename(path) {
  return (path || '').split('/').pop() || 'file.png'
}
</script>

<template>
  <aside class="export-panel">
    <div class="panel-block">
      <div class="block-head">
        <h2>NB3 Production Upscale</h2>
        <span v-if="exportPackage" class="spec-meta tabular">
          {{ exportPackage.width }}×{{ exportPackage.height }} · {{ exportPackage.dpi }} DPI
        </span>
        <span v-else class="spec-meta">Nano Banana 3</span>
      </div>

      <div class="field-stack">
        <div class="field">
          <span class="label-row">
            <span>Target Resolution</span>
            <span v-if="methodLabel" class="sub">{{ methodLabel }}</span>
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

        <label class="check-toggle">
          <input
            type="checkbox"
            :checked="includeRegMarks"
            :disabled="busy"
            @change="emit('update:includeRegMarks', $event.target.checked)"
          />
          <span>Registration marks on film positives</span>
        </label>

        <p v-if="exportPackage?.note" class="package-note">{{ exportPackage.note }}</p>

        <template v-if="!exportPackage">
          <button
            type="button"
            class="btn btn-primary full-btn"
            :disabled="!visibleLayers.length || busy"
            @click="emit('build-export')"
          >
            {{ exporting ? 'Upscaling Plates via NB3...' : 'Upscale & Build Print Package (NB3)' }}
          </button>
        </template>

        <template v-else>
          <button
            type="button"
            class="btn btn-primary full-btn"
            :disabled="busy"
            @click="emit('download-zip')"
          >
            Download Print Shop ZIP
          </button>
          <button
            type="button"
            class="btn btn-secondary btn-sm full-btn"
            :disabled="!visibleLayers.length || busy"
            @click="emit('build-export')"
          >
            {{ exporting ? 'Rebuilding...' : 'Rebuild Package' }}
          </button>
        </template>

        <div v-if="errorMessage" class="error-box" role="alert">
          {{ errorMessage }}
        </div>
      </div>
    </div>

    <div class="panel-block">
      <div class="block-head">
        <h2>Print Shop Spec</h2>
        <span class="spec-meta tabular">~{{ estimatedWidthInches }}" W</span>
      </div>

      <dl class="spec-list tabular">
        <div class="spec-row">
          <dt>Blank</dt>
          <dd>Style 2001 Fine Jersey</dd>
        </div>
        <div class="spec-row">
          <dt>Garment</dt>
          <dd class="garment-val">
            <span class="swatch-sq" :style="{ backgroundColor: activeColor.hex }" />
            <span>{{ activeColor.name }} ({{ activeColor.hex.toUpperCase() }})</span>
          </dd>
        </div>
        <div class="spec-row">
          <dt>Style</dt>
          <dd>{{ templateName || 'Custom Screen Print' }}</dd>
        </div>
        <div class="spec-row">
          <dt>Screens</dt>
          <dd>{{ visibleLayers.length }} spot {{ visibleLayers.length === 1 ? 'ink' : 'inks' }}</dd>
        </div>
      </dl>

      <div v-if="recommendUnderbase" class="underbase-box">
        Dark garment — flash white underbase screen recommended. Cutouts remain unprinted negative space.
      </div>

      <div class="ink-schedule tabular">
        <div
          v-for="(item, idx) in exportPackage ? exportPackage.separations : visibleLayers"
          :key="item.index ?? idx"
          class="schedule-row"
        >
          <div class="schedule-left">
            <span class="swatch-sq" :style="{ backgroundColor: item.hex }" />
            <strong>{{ item.label }}</strong>
            <span>{{ item.hex.toUpperCase() }}</span>
          </div>
          <span v-if="item.cmyk" class="cmyk-readout">
            CMYK {{ item.cmyk.join('/') }}
          </span>
        </div>
      </div>
    </div>

    <div v-if="exportPackage" class="panel-block">
      <div class="block-head">
        <h2>Individual Files</h2>
        <span class="spec-meta">{{ exportPackage.separations.length * 2 + 2 }} assets</span>
      </div>

      <div class="files-list">
        <button
          v-if="exportPackage.mockup_preview_png_base64"
          type="button"
          class="file-btn"
          @click="
            emit('download-file', {
              base64: exportPackage.mockup_preview_png_base64,
              filename: 'mockup-shirt-preview.png',
              mimeType: 'image/png',
            })
          "
        >
          <span>Composite Shirt Preview (.png)</span>
          <span class="file-act">Save</span>
        </button>

        <button
          type="button"
          class="file-btn"
          @click="
            emit('download-file', {
              base64: exportPackage.composite_artwork_png_base64,
              filename: exportPackage.composite_filename,
              mimeType: 'image/png',
            })
          "
        >
          <span>Composite Artwork RGBA (.png)</span>
          <span class="file-act">Save</span>
        </button>

        <button type="button" class="file-btn" @click="emit('download-spec')">
          <span>Print Shop Spec Sheet (.txt)</span>
          <span class="file-act">Save</span>
        </button>

        <div class="file-group-label">Spot Ink Separations</div>
        <button
          v-for="sep in exportPackage.separations"
          :key="`sep-dl-${sep.index}`"
          type="button"
          class="file-btn tabular"
          @click="
            emit('download-file', {
              base64: sep.png_base64,
              filename: basename(sep.filename),
              mimeType: 'image/png',
            })
          "
        >
          <span class="file-with-swatch">
            <span class="swatch-sq" :style="{ backgroundColor: sep.hex }" />
            <span>{{ basename(sep.filename) }}</span>
          </span>
          <span class="file-act">Save</span>
        </button>

        <div class="file-group-label">Solid Black Film Positives (300 DPI)</div>
        <button
          v-for="film in exportPackage.film_positives"
          :key="`film-dl-${film.index}`"
          type="button"
          class="file-btn tabular"
          @click="
            emit('download-file', {
              base64: film.png_base64,
              filename: basename(film.filename),
              mimeType: 'image/png',
            })
          "
        >
          <span>{{ basename(film.filename) }}</span>
          <span class="file-act">Save</span>
        </button>
      </div>
    </div>

    <div class="panel-block brief-footer">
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

.check-toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink);
  cursor: pointer;
}

.check-toggle input[type='checkbox'] {
  accent-color: var(--ink);
  width: 14px;
  height: 14px;
  flex-shrink: 0;
}

.package-note {
  margin: 0;
  font-size: 11px;
  line-height: 1.4;
  color: var(--ink-muted);
}

.full-btn {
  width: 100%;
}

.spec-list {
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 12px;
}

.spec-row {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 10px;
}

.spec-row dt {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--ink-muted);
}

.spec-row dd {
  margin: 0;
  color: var(--ink);
  font-weight: 600;
  text-align: right;
}

.garment-val {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.swatch-sq {
  width: 11px;
  height: 11px;
  border: 1px solid rgba(0, 0, 0, 0.28);
  flex-shrink: 0;
}

.underbase-box {
  margin-top: 12px;
  padding: 9px 11px;
  border: 1px solid var(--warn-border);
  background: var(--warn-bg);
  color: var(--warn-ink);
  font-size: 11px;
  line-height: 1.4;
}

.ink-schedule {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.schedule-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 8px;
  border: 1px solid var(--rule);
  background: var(--surface-tint);
  font-size: 11px;
}

.schedule-left {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.cmyk-readout {
  color: var(--ink-muted);
  font-size: 10px;
}

.files-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.file-group-label {
  margin-top: 6px;
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-muted);
}

.file-btn {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 10px;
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

.file-act {
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-secondary);
  flex-shrink: 0;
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
