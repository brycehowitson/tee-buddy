<script setup>
import { computed } from 'vue'
import ColorWall from './ColorWall.vue'

const props = defineProps({
  shirtColors: { type: Array, required: true },
  selectedColorId: { type: String, required: true },
  customHex: { type: String, default: '' },
  activeColor: { type: Object, required: true },
  inkLayers: { type: Array, default: () => [] },
  layerMethod: { type: String, default: '' },
  layerNote: { type: String, default: '' },
  recoloringIndex: { type: Number, default: -1 },
  designScale: { type: Number, required: true },
  designOffsetX: { type: Number, required: true },
  designOffsetY: { type: Number, required: true },
  blendInk: { type: Boolean, required: true },
  wrinkleWarp: { type: Boolean, required: true },
  hasDisplacement: { type: Boolean, default: false },
  designPngBase64: { type: String, default: '' },
  templateName: { type: String, default: '' },
  meta: { type: Object, default: null },
  generating: { type: Boolean, default: false },
  separating: { type: Boolean, default: false },
  errorMessage: { type: String, default: '' },
})

const emit = defineEmits([
  'select-color',
  'update:customHex',
  'toggle-layer',
  'update-pending-hex',
  'recolor-layer',
  'download-layer',
  'update:designScale',
  'update:designOffsetX',
  'update:designOffsetY',
  'update:blendInk',
  'update:wrinkleWarp',
  'reset-placement',
  'download-artwork',
  'download-preview',
  'back-preview',
  'edit-brief',
])

const busy = computed(() => props.generating || props.separating || props.recoloringIndex >= 0)

const isPlacementModified = computed(() => {
  return props.designScale !== 72 || props.designOffsetX !== 0 || props.designOffsetY !== 0
})

const hasVisibleLayer = computed(() => {
  return props.inkLayers.length === 0 || props.inkLayers.some((l) => l.visible !== false)
})

const methodLabel = computed(() => {
  if (props.layerMethod === 'nb3_layer_decomposition') return 'NB3 Layers'
  if (props.layerMethod === 'single_ink') return 'Single Ink'
  if (props.layerMethod === 'color_separation_fallback') return 'Color Split'
  return ''
})
</script>

<template>
  <aside class="refine-panel">
    <div v-if="inkLayers.length" class="panel-block">
      <div class="block-head">
        <h2>Ink Layers</h2>
        <span v-if="methodLabel" class="spec-meta">{{ methodLabel }}</span>
      </div>

      <p v-if="layerNote" class="layer-note">{{ layerNote }}</p>

      <div class="layers-list">
        <div
          v-for="layer in inkLayers"
          :key="layer.index"
          class="layer-row"
          :class="{ 'is-hidden': layer.visible === false }"
        >
          <div class="layer-top">
            <button
              type="button"
              class="vis-btn tabular"
              :class="{ on: layer.visible !== false }"
              :aria-pressed="layer.visible !== false"
              @click="emit('toggle-layer', layer.index)"
            >
              <span class="vis-box" aria-hidden="true" />
              <span>{{ layer.visible !== false ? 'Show' : 'Hide' }}</span>
            </button>

            <div class="layer-identity tabular">
              <strong>{{ layer.label }}</strong>
              <span class="swatch-sq" :style="{ backgroundColor: layer.hex }" />
              <span class="hex-readout">{{ layer.hex.toUpperCase() }}</span>
            </div>
          </div>

          <div class="layer-actions">
            <label class="target-picker tabular" :title="`Choose new target ink color for ${layer.label}`">
              <input
                type="color"
                :value="layer.pendingHex || layer.hex"
                :disabled="busy"
                @input="emit('update-pending-hex', { index: layer.index, hex: $event.target.value })"
              />
              <span>{{ (layer.pendingHex || layer.hex).toUpperCase() }}</span>
            </label>

            <button
              type="button"
              class="btn btn-secondary btn-xs recolor-btn"
              :disabled="
                busy ||
                (layer.pendingHex || layer.hex).toUpperCase() === layer.hex.toUpperCase()
              "
              @click="emit('recolor-layer', layer.index)"
            >
              {{ recoloringIndex === layer.index ? 'Recoloring...' : 'Recolor' }}
            </button>

            <button
              type="button"
              class="btn btn-secondary btn-xs"
              :disabled="busy"
              :title="`Download ${layer.label} transparent PNG plate`"
              @click="emit('download-layer', layer)"
            >
              PNG
            </button>
          </div>
        </div>
      </div>

      <div v-if="errorMessage" class="error-box" style="margin-top: 12px" role="alert">
        {{ errorMessage }}
      </div>
    </div>

    <div class="panel-block">
      <ColorWall
        :shirt-colors="shirtColors"
        :selected-color-id="selectedColorId"
        :custom-hex="customHex"
        :active-hex="activeColor.hex"
        subtitle="Instant colorway swap"
        @select-color="emit('select-color', $event)"
        @update:custom-hex="emit('update:customHex', $event)"
      />
    </div>

    <div class="panel-block">
      <div class="block-head">
        <h2>Artwork Placement</h2>
        <button
          v-if="isPlacementModified"
          type="button"
          class="text-reset"
          @click="emit('reset-placement')"
        >
          Reset
        </button>
      </div>

      <div class="sliders-stack tabular">
        <label class="slider-control">
          <span class="slider-label">
            <span>Artwork Scale</span>
            <span>{{ designScale }}%</span>
          </span>
          <input
            type="range"
            min="40"
            max="115"
            :value="designScale"
            @input="emit('update:designScale', Number($event.target.value))"
          />
        </label>

        <label class="slider-control">
          <span class="slider-label">
            <span>Vertical Position</span>
            <span>{{ designOffsetY }}px</span>
          </span>
          <input
            type="range"
            min="-90"
            max="90"
            :value="designOffsetY"
            @input="emit('update:designOffsetY', Number($event.target.value))"
          />
        </label>

        <label class="slider-control">
          <span class="slider-label">
            <span>Horizontal Position</span>
            <span>{{ designOffsetX }}px</span>
          </span>
          <input
            type="range"
            min="-60"
            max="60"
            :value="designOffsetX"
            @input="emit('update:designOffsetX', Number($event.target.value))"
          />
        </label>
      </div>
    </div>

    <div class="panel-block">
      <div class="block-head">
        <h2>Print Finish</h2>
      </div>
      <div class="toggles-stack">
        <label class="check-toggle">
          <input
            type="checkbox"
            :checked="blendInk"
            @change="emit('update:blendInk', $event.target.checked)"
          />
          <span>Ink Blend</span>
          <span class="toggle-hint">Soften ink into cotton grain</span>
        </label>
        <label v-if="hasDisplacement" class="check-toggle">
          <input
            type="checkbox"
            :checked="wrinkleWarp"
            @change="emit('update:wrinkleWarp', $event.target.checked)"
          />
          <span>Wrinkle Warp</span>
          <span class="toggle-hint">Follow garment folds</span>
        </label>
      </div>
    </div>

    <div class="panel-block export-block">
      <div class="block-head">
        <h2>Export Files</h2>
        <span v-if="meta?.width" class="spec-meta tabular">
          {{ meta.width }}×{{ meta.height }} RGBA
        </span>
      </div>

      <div class="export-stack">
        <button
          type="button"
          class="btn btn-primary"
          :disabled="!designPngBase64 || busy"
          @click="emit('download-preview')"
        >
          Download Shirt Preview
        </button>
        <button
          type="button"
          class="btn btn-secondary"
          :disabled="(!designPngBase64 && !inkLayers.length) || !hasVisibleLayer || busy"
          @click="emit('download-artwork')"
        >
          Download Artwork PNG
        </button>
      </div>
    </div>

    <div class="panel-block brief-footer">
      <div class="brief-meta">
        <span class="brief-label">Style</span>
        <strong>{{ templateName || 'Custom Print' }}</strong>
      </div>

      <div v-if="!inkLayers.length && errorMessage" class="error-box" role="alert">
        {{ errorMessage }}
      </div>

      <div class="nav-actions">
        <button
          type="button"
          class="btn btn-secondary btn-sm"
          :disabled="busy"
          @click="emit('back-preview')"
        >
          ← Preview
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
.refine-panel {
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

.layer-note {
  margin: 0 0 10px;
  font-size: 11px;
  line-height: 1.4;
  color: var(--ink-muted);
}

.layers-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.layer-row {
  padding: 10px 12px;
  border: 1px solid var(--rule);
  background: var(--paper);
  display: flex;
  flex-direction: column;
  gap: 8px;
  transition: background-color var(--transition);
}

.layer-row.is-hidden .layer-identity,
.layer-row.is-hidden .layer-actions {
  opacity: 0.5;
}

.layer-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.vis-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 8px;
  border: 1px solid var(--rule-strong);
  background: var(--paper);
  color: var(--ink-secondary);
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.vis-box {
  width: 8px;
  height: 8px;
  border: 1px solid currentColor;
  background: transparent;
}

.vis-btn.on {
  background: var(--ink);
  color: var(--paper);
}

.vis-btn.on .vis-box {
  background: var(--paper);
}

.layer-identity {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}

.swatch-sq {
  width: 12px;
  height: 12px;
  border: 1px solid rgba(0, 0, 0, 0.25);
  flex-shrink: 0;
}

.hex-readout {
  font-size: 11px;
  color: var(--ink-muted);
}

.layer-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.target-picker {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 8px;
  border: 1px solid var(--rule-strong);
  background: var(--surface-tint);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}

.target-picker input[type='color'] {
  width: 15px;
  height: 15px;
  padding: 0;
  border: 1px solid var(--rule-strong);
  background: transparent;
  cursor: pointer;
}

.btn-xs {
  padding: 5px 10px;
  font-size: 10px;
  height: 28px;
}

.recolor-btn {
  flex: 1;
}

.text-reset {
  padding: 0;
  border: none;
  background: transparent;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-secondary);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.text-reset:hover {
  color: var(--ink);
}

.sliders-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.slider-control {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.slider-label {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-secondary);
}

.toggles-stack {
  display: flex;
  flex-direction: column;
  gap: 10px;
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

.toggle-hint {
  margin-left: auto;
  font-size: 11px;
  font-weight: 400;
  color: var(--ink-muted);
}

.export-stack {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.brief-footer {
  display: flex;
  flex-direction: column;
  gap: 12px;
  background: var(--surface-tint);
}

.brief-meta {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  font-size: 12px;
}

.brief-label {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-muted);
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
