<script setup>
import { computed, onMounted, ref } from 'vue'
import TemplateSelector from './components/TemplateSelector.vue'
import DesignControls from './components/DesignControls.vue'
import ShirtCanvas from './components/ShirtCanvas.vue'
import ColorWall from './components/ColorWall.vue'
import PreviewPanel from './components/PreviewPanel.vue'
import RefinementPanel from './components/RefinementPanel.vue'
import {
  fetchHealth,
  fetchTemplates,
  generateDesign,
  recolorLayer,
  separateLayers,
  validateDesignPrompt,
} from './services/api'

const health = ref(null)
const templates = ref([])
const shirtColors = ref([])

// 1: Brief -> 2: Preview -> 3: Refine
const currentStep = ref(1)

const selectedTemplateId = ref('retro-80s')
const selectedColorId = ref('black')
const customHex = ref('')
const topic = ref('')
const shirtText = ref('')
const artNotes = ref('')
const imageSize = ref('1K')
const maxInkColors = ref(2)
const inkColors = ref(['#f7f7f5', '#c81e1e', '#e8b923'])

// Placement & finish state (preserved across steps)
const designScale = ref(72)
const designOffsetX = ref(0)
const designOffsetY = ref(0)
const previewZoom = ref(1)
const blendInk = ref(true)
const wrinkleWarp = ref(true)
const hasDisplacement = ref(false)

const previewCanvasRef = ref(null)
const refineCanvasRef = ref(null)

const validating = ref(false)
const generating = ref(false)
const separating = ref(false)
const recoloringIndex = ref(-1)
const validation = ref(null)
const errorMessage = ref('')

const designPngBase64 = ref('')
const designMeta = ref(null)
const generationInteractionId = ref('')
const generatedInkColors = ref([])

const inkLayers = ref([])
const layerMethod = ref('')
const layerNote = ref('')

const busy = computed(() => generating.value || separating.value || recoloringIndex.value >= 0)

const canvasStatusMessage = computed(() => {
  if (generating.value) return 'Generating transparent RGBA print...'
  if (separating.value) return 'Separating ink layers via Nano Banana 3...'
  if (recoloringIndex.value >= 0) {
    return `Recoloring Ink ${recoloringIndex.value + 1} via Nano Banana 3...`
  }
  return ''
})

const activeShirtColor = computed(() => {
  if (customHex.value) {
    return {
      id: 'custom',
      name: customHex.value.toUpperCase(),
      hex: customHex.value,
      shadow: '#09090b',
      highlight: customHex.value,
    }
  }
  return (
    shirtColors.value.find((c) => c.id === selectedColorId.value) || {
      id: 'black',
      name: 'Black',
      hex: '#161616',
      shadow: '#070707',
      highlight: '#2d2d2d',
    }
  )
})

const activeTemplateName = computed(() => {
  return templates.value.find((t) => t.id === selectedTemplateId.value)?.name || ''
})

onMounted(async () => {
  try {
    const [tplData, healthData] = await Promise.all([
      fetchTemplates(),
      fetchHealth().catch(() => null),
    ])
    templates.value = tplData.templates || []
    shirtColors.value = tplData.shirt_colors || []
    health.value = healthData

    if (templates.value.length && !topic.value) {
      const first = templates.value[0]
      selectedTemplateId.value = first.id
      topic.value = first.example_topic
      shirtText.value = first.example_text
      if (first.recommended_shirts?.length) {
        selectedColorId.value = first.recommended_shirts[0]
      }
    }
  } catch (err) {
    errorMessage.value = `Could not reach backend API: ${err.message}`
  }
})

async function goToStep(step) {
  if (busy.value) return
  if (step > 1 && !designPngBase64.value) return

  if (step === 3 && inkLayers.value.length === 0) {
    await handleEnterRefine()
    return
  }

  currentStep.value = step
  if (step === 1) {
    previewZoom.value = 1
  }
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function handleLayersReady({ hasDisplacement: hasDisp }) {
  hasDisplacement.value = hasDisp
}

function handleResetPlacement() {
  designScale.value = 72
  designOffsetX.value = 0
  designOffsetY.value = 0
}

function handleDownloadArtwork() {
  if (currentStep.value === 3 && refineCanvasRef.value) {
    refineCanvasRef.value.downloadVisibleArtworkPng()
    return
  }
  if (currentStep.value === 2 && previewCanvasRef.value) {
    previewCanvasRef.value.downloadVisibleArtworkPng()
    return
  }
  if (!designPngBase64.value) return
  const link = document.createElement('a')
  link.href = `data:image/png;base64,${designPngBase64.value}`
  link.download = 'tee-buddy-artwork-rgba.png'
  link.click()
}

function handleDownloadPreview() {
  if (currentStep.value === 3) {
    refineCanvasRef.value?.downloadCompositePreview()
  } else {
    previewCanvasRef.value?.downloadCompositePreview()
  }
}

function handleDownloadSingleLayer(layer) {
  if (!layer?.png_base64) return
  const link = document.createElement('a')
  link.href = `data:image/png;base64,${layer.png_base64}`
  link.download = `tee-buddy-ink-${layer.index + 1}.png`
  link.click()
}

function handleUseExample(tpl) {
  selectedTemplateId.value = tpl.id
  topic.value = tpl.example_topic
  shirtText.value = tpl.example_text
  if (tpl.recommended_shirts?.length) {
    selectedColorId.value = tpl.recommended_shirts[0]
    customHex.value = ''
  }
  validation.value = null
  errorMessage.value = ''
}

function handleApplySuggestion() {
  if (!validation.value) return
  if (validation.value.suggested_topic) {
    topic.value = validation.value.suggested_topic
  }
  if (validation.value.suggested_text !== null && validation.value.suggested_text !== undefined) {
    shirtText.value = validation.value.suggested_text
  }
  validation.value = null
}

async function handleValidate() {
  validating.value = true
  errorMessage.value = ''
  try {
    validation.value = await validateDesignPrompt({
      template_id: selectedTemplateId.value,
      topic: topic.value,
      shirt_text: shirtText.value,
    })
  } catch (err) {
    errorMessage.value = err.message
  } finally {
    validating.value = false
  }
}

async function handleGenerate() {
  generating.value = true
  errorMessage.value = ''
  try {
    const requestedInks = inkColors.value.slice(0, maxInkColors.value)
    const res = await generateDesign({
      template_id: selectedTemplateId.value,
      topic: topic.value,
      shirt_text: shirtText.value,
      art_direction_notes: artNotes.value,
      image_size: imageSize.value,
      shirt_color_name: activeShirtColor.value.name,
      shirt_color_hex: activeShirtColor.value.hex,
      max_ink_colors: maxInkColors.value,
      ink_colors: requestedInks,
    })
    validation.value = res.validation
    if (res.approved && res.design_png_base64) {
      designPngBase64.value = res.design_png_base64
      generationInteractionId.value = res.interaction_id || ''
      generatedInkColors.value = res.ink_colors?.length ? res.ink_colors : requestedInks
      inkLayers.value = []
      layerMethod.value = ''
      layerNote.value = ''
      designMeta.value = {
        model_used: res.model_used,
        native_rgba_used: res.native_rgba_used,
        width: res.width,
        height: res.height,
        prompt_used: res.prompt_used,
      }
      currentStep.value = 2
      window.scrollTo({ top: 0, behavior: 'smooth' })
    }
  } catch (err) {
    errorMessage.value = err.message
  } finally {
    generating.value = false
  }
}

async function handleEnterRefine() {
  if (!designPngBase64.value) return
  if (inkLayers.value.length > 0) {
    currentStep.value = 3
    window.scrollTo({ top: 0, behavior: 'smooth' })
    return
  }

  separating.value = true
  errorMessage.value = ''
  try {
    const inks = generatedInkColors.value.length
      ? generatedInkColors.value
      : inkColors.value.slice(0, maxInkColors.value)

    const res = await separateLayers({
      design_png_base64: designPngBase64.value,
      ink_colors: inks,
      interaction_id: generationInteractionId.value || null,
      image_size: imageSize.value,
    })

    inkLayers.value = (res.layers || []).map((layer) => ({
      ...layer,
      hex: layer.hex.toUpperCase(),
      pendingHex: layer.hex.toUpperCase(),
      visible: true,
    }))
    layerMethod.value = res.method || ''
    layerNote.value = res.note || ''
    currentStep.value = 3
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } catch (err) {
    errorMessage.value = err.message
  } finally {
    separating.value = false
  }
}

function handleToggleLayer(index) {
  inkLayers.value = inkLayers.value.map((layer) =>
    layer.index === index ? { ...layer, visible: !(layer.visible !== false) } : layer
  )
}

function handleUpdatePendingHex({ index, hex }) {
  const normalized = hex.toUpperCase()
  inkLayers.value = inkLayers.value.map((layer) =>
    layer.index === index ? { ...layer, pendingHex: normalized } : layer
  )
}

async function handleRecolorLayer(index) {
  const target = inkLayers.value.find((layer) => layer.index === index)
  if (!target) return
  const nextHex = (target.pendingHex || target.hex).toUpperCase()
  if (nextHex === target.hex.toUpperCase()) return

  recoloringIndex.value = index
  errorMessage.value = ''
  try {
    const prevId =
      target.interaction_id &&
      (target.source === 'single_ink' || target.source === 'nb3_recolor')
        ? target.interaction_id
        : null

    const res = await recolorLayer({
      layer_png_base64: target.png_base64,
      from_hex: target.hex,
      to_hex: nextHex,
      layer_label: target.label,
      shirt_color_name: activeShirtColor.value.name,
      shirt_color_hex: activeShirtColor.value.hex,
      image_size: imageSize.value,
      previous_interaction_id: prevId,
    })

    inkLayers.value = inkLayers.value.map((layer) =>
      layer.index === index
        ? {
            ...layer,
            png_base64: res.layer_png_base64,
            hex: res.hex.toUpperCase(),
            pendingHex: res.hex.toUpperCase(),
            visible: true,
            interaction_id: res.interaction_id || layer.interaction_id,
            source: 'nb3_recolor',
          }
        : layer
    )
  } catch (err) {
    errorMessage.value = err.message
  } finally {
    recoloringIndex.value = -1
  }
}
</script>

<template>
  <div class="studio-page">
    <header class="masthead">
      <div class="masthead-left">
        <span class="wordmark">TEE BUDDY</span>
        <span class="masthead-divider" aria-hidden="true">/</span>
        <span class="masthead-spec">Style 2001 Fine Jersey</span>
      </div>

      <nav class="step-switcher" aria-label="Studio workflow">
        <button
          type="button"
          class="step-btn"
          :class="{ active: currentStep === 1 }"
          :disabled="busy"
          @click="goToStep(1)"
        >
          1. Brief
        </button>
        <button
          type="button"
          class="step-btn"
          :class="{ active: currentStep === 2 }"
          :disabled="!designPngBase64 || busy"
          :title="designPngBase64 ? 'Inspect artwork on garment' : 'Generate artwork first'"
          @click="goToStep(2)"
        >
          2. Preview
        </button>
        <button
          type="button"
          class="step-btn"
          :class="{ active: currentStep === 3 }"
          :disabled="!designPngBase64 || busy"
          :title="designPngBase64 ? 'Separate ink layers, recolor, and export' : 'Generate artwork first'"
          @click="goToStep(3)"
        >
          3. Refine
        </button>
      </nav>

      <div class="masthead-right tabular">
        <span v-if="designMeta?.width" class="spec-item">
          {{ designMeta.width }}×{{ designMeta.height }} RGBA
        </span>
        <span class="spec-item">100% Cotton Blank</span>
      </div>
    </header>

    <!-- STEP 1: BRIEF & STYLE (Compact Preview + Prompt/Style/Spot Ink Setup) -->
    <main v-if="currentStep === 1" class="workspace workspace-step1">
      <div class="stage-column">
        <div class="stage-bar">
          <div class="garment-tag tabular">
            <strong>{{ activeShirtColor.name }}</strong>
            <span class="hex-readout">{{ activeShirtColor.hex.toUpperCase() }}</span>
          </div>
          <span class="stage-note">Blank Preview</span>
        </div>

        <ShirtCanvas
          compact
          :active-color="activeShirtColor"
          :design-png-base64="designPngBase64"
          :layers="inkLayers"
          :design-scale="designScale"
          :design-offset-x="designOffsetX"
          :design-offset-y="designOffsetY"
          :blend-ink="blendInk"
          :wrinkle-warp="wrinkleWarp"
          :preview-zoom="1"
          :generating="generating"
          :status-message="canvasStatusMessage"
          @layers-ready="handleLayersReady"
        />

        <div class="setup-dock">
          <ColorWall
            :shirt-colors="shirtColors"
            :selected-color-id="selectedColorId"
            :custom-hex="customHex"
            :active-hex="activeShirtColor.hex"
            subtitle="Negative space ground"
            @select-color="selectedColorId = $event"
            @update:custom-hex="customHex = $event"
          />

          <button
            v-if="designPngBase64"
            type="button"
            class="btn btn-secondary btn-sm refine-jump-btn"
            @click="goToStep(2)"
          >
            Return to Preview →
          </button>
        </div>
      </div>

      <div class="inspector-column">
        <TemplateSelector
          :templates="templates"
          :selected-id="selectedTemplateId"
          @select="selectedTemplateId = $event"
          @use-example="handleUseExample"
        />

        <DesignControls
          v-model:topic="topic"
          v-model:shirt-text="shirtText"
          v-model:art-notes="artNotes"
          v-model:image-size="imageSize"
          v-model:max-ink-colors="maxInkColors"
          v-model:ink-colors="inkColors"
          :shirt-color="activeShirtColor"
          :validating="validating"
          :generating="generating"
          :validation="validation"
          :error-message="errorMessage"
          @validate="handleValidate"
          @generate="handleGenerate"
          @apply-suggestion="handleApplySuggestion"
        />

        <footer v-if="health" class="spec-colophon tabular">
          <span>Los Angeles Print Format</span>
          <span>{{ health.models?.image || 'Studio Engine' }}</span>
        </footer>
      </div>
    </main>

    <!-- STEP 2: PREVIEW (Large Stage + Garment Colorways + Separate Ink Layers CTA) -->
    <main v-else-if="currentStep === 2" class="workspace workspace-step2">
      <div class="stage-column">
        <div class="stage-bar">
          <div class="garment-tag tabular">
            <strong>{{ activeShirtColor.name }}</strong>
            <span class="hex-readout">{{ activeShirtColor.hex.toUpperCase() }}</span>
          </div>

          <div class="zoom-segmented" role="group" aria-label="Preview zoom">
            <button
              v-for="preset in [
                { label: '1×', val: 1 },
                { label: '1.75×', val: 1.75 },
                { label: '2.5×', val: 2.5 },
              ]"
              :key="preset.val"
              type="button"
              class="zoom-seg-btn tabular"
              :class="{ active: Math.abs(previewZoom - preset.val) < 0.05 }"
              @click="previewZoom = preset.val"
            >
              {{ preset.label }}
            </button>
          </div>
        </div>

        <ShirtCanvas
          ref="previewCanvasRef"
          :active-color="activeShirtColor"
          :design-png-base64="designPngBase64"
          :layers="inkLayers"
          :design-scale="designScale"
          :design-offset-x="designOffsetX"
          :design-offset-y="designOffsetY"
          :blend-ink="blendInk"
          :wrinkle-warp="wrinkleWarp"
          :preview-zoom="previewZoom"
          :generating="generating || separating"
          :status-message="canvasStatusMessage"
          @layers-ready="handleLayersReady"
        />
      </div>

      <div class="inspector-column">
        <PreviewPanel
          v-model:custom-hex="customHex"
          :shirt-colors="shirtColors"
          :selected-color-id="selectedColorId"
          :active-color="activeShirtColor"
          :template-name="activeTemplateName"
          :ink-colors="generatedInkColors"
          :has-separated-layers="inkLayers.length > 0"
          :design-png-base64="designPngBase64"
          :meta="designMeta"
          :generating="generating"
          :separating="separating"
          :error-message="errorMessage"
          @select-color="selectedColorId = $event"
          @enter-refine="handleEnterRefine"
          @edit-brief="goToStep(1)"
          @regenerate="handleGenerate"
          @download-artwork="handleDownloadArtwork"
          @download-preview="handleDownloadPreview"
        />
      </div>
    </main>

    <!-- STEP 3: REFINE & EXPORT (Large Multi-Layer Stage + Per-Ink Toggle & NB3 Recolor) -->
    <main v-else class="workspace workspace-step3">
      <div class="stage-column">
        <div class="stage-bar">
          <div class="garment-tag tabular">
            <strong>{{ activeShirtColor.name }}</strong>
            <span class="hex-readout">{{ activeShirtColor.hex.toUpperCase() }}</span>
          </div>

          <div class="zoom-segmented" role="group" aria-label="Preview zoom">
            <button
              v-for="preset in [
                { label: '1×', val: 1 },
                { label: '1.75×', val: 1.75 },
                { label: '2.5×', val: 2.5 },
              ]"
              :key="preset.val"
              type="button"
              class="zoom-seg-btn tabular"
              :class="{ active: Math.abs(previewZoom - preset.val) < 0.05 }"
              @click="previewZoom = preset.val"
            >
              {{ preset.label }}
            </button>
          </div>
        </div>

        <ShirtCanvas
          ref="refineCanvasRef"
          :active-color="activeShirtColor"
          :design-png-base64="designPngBase64"
          :layers="inkLayers"
          :design-scale="designScale"
          :design-offset-x="designOffsetX"
          :design-offset-y="designOffsetY"
          :blend-ink="blendInk"
          :wrinkle-warp="wrinkleWarp"
          :preview-zoom="previewZoom"
          :generating="busy"
          :status-message="canvasStatusMessage"
          @layers-ready="handleLayersReady"
        />
      </div>

      <div class="inspector-column">
        <RefinementPanel
          v-model:custom-hex="customHex"
          v-model:design-scale="designScale"
          v-model:design-offset-x="designOffsetX"
          v-model:design-offset-y="designOffsetY"
          v-model:blend-ink="blendInk"
          v-model:wrinkle-warp="wrinkleWarp"
          :shirt-colors="shirtColors"
          :selected-color-id="selectedColorId"
          :active-color="activeShirtColor"
          :ink-layers="inkLayers"
          :layer-method="layerMethod"
          :layer-note="layerNote"
          :recoloring-index="recoloringIndex"
          :has-displacement="hasDisplacement"
          :design-png-base64="designPngBase64"
          :template-name="activeTemplateName"
          :meta="designMeta"
          :generating="generating"
          :separating="separating"
          :error-message="errorMessage"
          @select-color="selectedColorId = $event"
          @toggle-layer="handleToggleLayer"
          @update-pending-hex="handleUpdatePendingHex"
          @recolor-layer="handleRecolorLayer"
          @download-layer="handleDownloadSingleLayer"
          @reset-placement="handleResetPlacement"
          @download-artwork="handleDownloadArtwork"
          @download-preview="handleDownloadPreview"
          @back-preview="goToStep(2)"
          @edit-brief="goToStep(1)"
        />
      </div>
    </main>
  </div>
</template>

<style scoped>
.studio-page {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--paper);
}

.masthead {
  height: 54px;
  padding: 0 24px;
  border-bottom: 1px solid var(--rule-strong);
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  gap: 16px;
  background: var(--paper);
  position: sticky;
  top: 0;
  z-index: 20;
}

.masthead-left {
  display: flex;
  align-items: baseline;
  gap: 10px;
  min-width: 0;
}

.wordmark {
  font-size: 20px;
  font-weight: 800;
  letter-spacing: -0.04em;
  line-height: 1;
  color: var(--ink);
  white-space: nowrap;
}

.masthead-divider {
  color: var(--rule);
  font-weight: 400;
}

.masthead-spec {
  font-size: 12px;
  color: var(--ink-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.step-switcher {
  display: inline-flex;
  border: 1px solid var(--rule-strong);
}

.step-btn {
  padding: 7px 14px;
  border: none;
  border-right: 1px solid var(--rule-strong);
  background: var(--paper);
  color: var(--ink);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  white-space: nowrap;
  transition: background-color var(--transition), color var(--transition);
}

.step-btn:last-child {
  border-right: none;
}

.step-btn:hover:not(.active):not(:disabled) {
  background: var(--surface-tint);
}

.step-btn.active {
  background: var(--ink);
  color: var(--paper);
}

.step-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.masthead-right {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 16px;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--ink-secondary);
  white-space: nowrap;
}

.workspace {
  flex: 1;
  display: grid;
  align-items: start;
}

/* Step 1: Compact preview on left, spacious brief & templates on right */
.workspace-step1 {
  grid-template-columns: 360px minmax(0, 1fr);
}

/* Step 2: Large studio preview stage on left, colorway & separate CTA on right */
.workspace-step2 {
  grid-template-columns: minmax(0, 1fr) 360px;
}

/* Step 3: Large multi-layer studio stage on left, ink layers/recolor/placement on right */
.workspace-step3 {
  grid-template-columns: minmax(0, 1fr) 380px;
}

.stage-column {
  border-right: 1px solid var(--rule-strong);
  position: sticky;
  top: 54px;
  background: var(--paper);
}

.stage-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 20px;
  border-bottom: 1px solid var(--rule);
  background: var(--paper);
}

.garment-tag {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.hex-readout {
  font-size: 11px;
  color: var(--ink-muted);
}

.stage-note {
  font-size: 11px;
  color: var(--ink-muted);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.zoom-segmented {
  display: inline-flex;
  border: 1px solid var(--rule-strong);
}

.zoom-seg-btn {
  padding: 5px 11px;
  border: none;
  border-right: 1px solid var(--rule-strong);
  background: var(--paper);
  color: var(--ink);
  font-size: 11px;
  font-weight: 700;
  transition: background-color var(--transition), color var(--transition);
}

.zoom-seg-btn:last-child {
  border-right: none;
}

.zoom-seg-btn.active {
  background: var(--ink);
  color: var(--paper);
}

.setup-dock {
  padding: 18px 20px 22px;
  border-top: 1px solid var(--rule-strong);
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.refine-jump-btn {
  width: 100%;
}

.inspector-column {
  display: flex;
  flex-direction: column;
  background: var(--paper);
}

.spec-colophon {
  padding: 16px 28px 28px;
  border-top: 1px solid var(--rule);
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--ink-muted);
  letter-spacing: 0.03em;
}

@media (max-width: 960px) {
  .masthead {
    grid-template-columns: auto 1fr;
    padding: 0 16px;
  }

  .masthead-right,
  .masthead-spec,
  .masthead-divider {
    display: none;
  }

  .step-switcher {
    justify-self: end;
  }

  .workspace-step1,
  .workspace-step2,
  .workspace-step3 {
    grid-template-columns: 1fr;
  }

  .stage-column {
    position: static;
    border-right: none;
    border-bottom: 1px solid var(--rule-strong);
  }
}
</style>
