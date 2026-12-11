<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import TemplateSelector from './components/TemplateSelector.vue'
import DesignControls from './components/DesignControls.vue'
import ShirtCanvas from './components/ShirtCanvas.vue'
import ColorWall from './components/ColorWall.vue'
import PreviewPanel from './components/PreviewPanel.vue'
import RefinementPanel from './components/RefinementPanel.vue'
import ExportPanel from './components/ExportPanel.vue'
import {
  fetchHealth,
  fetchTemplates,
  generateDesign,
  prepareExport,
  recolorLayer,
  separateLayers,
  validateDesignPrompt,
} from './services/api'

const health = ref(null)
const templates = ref([])
const shirtColors = ref([])

// 1: Brief -> 2: Preview -> 3: Refine -> 4: Export
const currentStep = ref(1)

const selectedTemplateId = ref('retro-80s')
const selectedColorId = ref('black')
const customHex = ref('')
const topic = ref('')
const shirtText = ref('')
const artNotes = ref('')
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

// Step 4 export & upscale settings
const exportResolution = ref('4K')
const includeRegMarks = ref(true)
const exporting = ref(false)
const exportPackage = ref(null)

const exportCanvasRef = ref(null)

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

const busy = computed(
  () => generating.value || separating.value || recoloringIndex.value >= 0 || exporting.value
)

const visibleInkLayers = computed(() =>
  inkLayers.value.filter((layer) => layer.visible !== false)
)

const canvasStatusMessage = computed(() => {
  if (generating.value) return 'Generating 1K transparent RGBA print...'
  if (separating.value) return 'Separating ink layers via Nano Banana 3...'
  if (recoloringIndex.value >= 0) {
    return `Recoloring Ink ${recoloringIndex.value + 1} via Nano Banana 3...`
  }
  if (exporting.value) {
    return `Upscaling ink plates to ${exportResolution.value} via Nano Banana 3...`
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

// Clear stale export package if garment color, placement, finish, or export options change
watch(
  [
    selectedColorId,
    customHex,
    designScale,
    designOffsetX,
    designOffsetY,
    blendInk,
    wrinkleWarp,
    exportResolution,
    includeRegMarks,
  ],
  () => {
    exportPackage.value = null
  }
)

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

  if ((step === 3 || step === 4) && inkLayers.value.length === 0) {
    await handleEnterRefine(step)
    return
  }

  currentStep.value = step
  if (step === 1 || step === 4) {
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

function basename(path) {
  return (path || '').split('/').pop() || 'file.png'
}

function downloadBase64File(base64, mimeType, filename) {
  if (!base64) return
  const link = document.createElement('a')
  link.href = `data:${mimeType};base64,${base64}`
  link.download = filename
  link.click()
}

function downloadTextFile(text, filename) {
  if (!text) return
  const blob = new Blob([text], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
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
      image_size: '1K',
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
      exportPackage.value = null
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

async function handleEnterRefine(destinationStep = 3) {
  if (!designPngBase64.value) return
  if (inkLayers.value.length > 0) {
    currentStep.value = destinationStep
    if (destinationStep === 4) previewZoom.value = 1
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
      image_size: '1K',
    })

    inkLayers.value = (res.layers || []).map((layer) => ({
      ...layer,
      hex: layer.hex.toUpperCase(),
      pendingHex: layer.hex.toUpperCase(),
      visible: true,
    }))
    layerMethod.value = res.method || ''
    layerNote.value = res.note || ''
    exportPackage.value = null
    currentStep.value = destinationStep
    if (destinationStep === 4) previewZoom.value = 1
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } catch (err) {
    errorMessage.value = err.message
  } finally {
    separating.value = false
  }
}

function handleToggleLayer(index) {
  exportPackage.value = null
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
      image_size: '1K',
      previous_interaction_id: prevId,
    })

    exportPackage.value = null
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

function handleEnterExport() {
  if (!visibleInkLayers.value.length) return
  previewZoom.value = 1
  errorMessage.value = ''
  currentStep.value = 4
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

async function handlePrepareExport() {
  if (!visibleInkLayers.value.length) {
    errorMessage.value = 'Show at least one ink layer before exporting.'
    return
  }

  exporting.value = true
  errorMessage.value = ''
  try {
    const mockupB64 = exportCanvasRef.value?.getCompositePreviewBase64() || ''
    const res = await prepareExport({
      layers: visibleInkLayers.value.map((layer) => ({
        index: layer.index,
        label: layer.label,
        hex: layer.hex,
        png_base64: layer.png_base64,
      })),
      target_size: exportResolution.value,
      include_registration_marks: includeRegMarks.value,
      template_name: activeTemplateName.value,
      shirt_color_name: activeShirtColor.value.name,
      shirt_color_hex: activeShirtColor.value.hex,
      design_scale: designScale.value,
      design_offset_x: designOffsetX.value,
      design_offset_y: designOffsetY.value,
      mockup_preview_png_base64: mockupB64,
    })

    exportPackage.value = {
      ...res,
      mockup_preview_png_base64: mockupB64,
    }
  } catch (err) {
    errorMessage.value = err.message
  } finally {
    exporting.value = false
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
          :title="designPngBase64 ? 'Separate ink layers, recolor, and place' : 'Generate artwork first'"
          @click="goToStep(3)"
        >
          3. Refine
        </button>
        <button
          type="button"
          class="step-btn"
          :class="{ active: currentStep === 4 }"
          :disabled="!designPngBase64 || busy"
          :title="designPngBase64 ? 'Upscale via NB3 & export print-shop package' : 'Generate artwork first'"
          @click="goToStep(4)"
        >
          4. Export
        </button>
      </nav>

      <div class="masthead-right tabular">
        <span v-if="exportPackage" class="spec-item">
          {{ exportPackage.width }}×{{ exportPackage.height }} · {{ exportPackage.dpi }} DPI
        </span>
        <span v-else-if="designMeta?.width" class="spec-item">
          {{ designMeta.width }}×{{ designMeta.height }} Draft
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
          @enter-refine="handleEnterRefine(3)"
          @edit-brief="goToStep(1)"
          @regenerate="handleGenerate"
        />
      </div>
    </main>

    <!-- STEP 3: REFINE (Large Multi-Layer Stage + Per-Ink Toggle & NB3 Recolor + Placement) -->
    <main v-else-if="currentStep === 3" class="workspace workspace-step3">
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
          @reset-placement="handleResetPlacement"
          @enter-export="handleEnterExport"
          @back-preview="goToStep(2)"
          @edit-brief="goToStep(1)"
        />
      </div>
    </main>

    <!-- STEP 4: EXPORT (NB3 Upscale + Separation Plates Proof Grid + Silk-Screen ZIP) -->
    <main v-else class="workspace workspace-step4">
      <div class="stage-column">
        <div class="stage-bar">
          <div class="garment-tag tabular">
            <strong>{{ activeShirtColor.name }}</strong>
            <span class="hex-readout">{{ activeShirtColor.hex.toUpperCase() }}</span>
          </div>
          <span class="stage-note tabular">
            {{
              exportPackage
                ? `${exportPackage.width}×${exportPackage.height} · ${exportPackage.dpi} DPI`
                : '1K Draft · Ready to Upscale'
            }}
          </span>
        </div>

        <ShirtCanvas
          ref="exportCanvasRef"
          :active-color="activeShirtColor"
          :design-png-base64="designPngBase64"
          :layers="inkLayers"
          :design-scale="designScale"
          :design-offset-x="designOffsetX"
          :design-offset-y="designOffsetY"
          :blend-ink="blendInk"
          :wrinkle-warp="wrinkleWarp"
          :preview-zoom="1"
          :generating="exporting"
          :status-message="canvasStatusMessage"
          @layers-ready="handleLayersReady"
        />

        <section v-if="exportPackage" class="plates-proof-section">
          <div class="proof-head tabular">
            <h2>Separation Plates &amp; Film Positives</h2>
            <span>{{ exportPackage.width }}×{{ exportPackage.height }} px · {{ exportPackage.dpi }} DPI</span>
          </div>

          <div class="plates-grid">
            <div
              v-for="(sep, idx) in exportPackage.separations"
              :key="`plate-proof-${sep.index}`"
              class="plate-pair-card"
            >
              <div class="plate-pair-header tabular">
                <span class="plate-title">
                  <span class="swatch-sq" :style="{ backgroundColor: sep.hex }" />
                  <strong>{{ sep.label }}</strong>
                  <span class="hex-readout">{{ sep.hex }}</span>
                </span>
                <span class="cmyk-tag">CMYK {{ sep.cmyk.join('/') }}</span>
              </div>

              <div class="plate-pair-thumbs">
                <div class="plate-thumb-col">
                  <div class="plate-thumb-box checker">
                    <img
                      :src="`data:image/png;base64,${sep.png_base64}`"
                      :alt="`${sep.label} ink separation`"
                    />
                  </div>
                  <button
                    type="button"
                    class="plate-dl-btn tabular"
                    @click="downloadBase64File(sep.png_base64, 'image/png', basename(sep.filename))"
                  >
                    Ink Separation (.png)
                  </button>
                </div>

                <div
                  v-if="exportPackage.film_positives[idx]"
                  class="plate-thumb-col"
                >
                  <div class="plate-thumb-box checker">
                    <img
                      :src="`data:image/png;base64,${exportPackage.film_positives[idx].png_base64}`"
                      :alt="`${sep.label} solid black film positive`"
                    />
                  </div>
                  <button
                    type="button"
                    class="plate-dl-btn tabular"
                    @click="
                      downloadBase64File(
                        exportPackage.film_positives[idx].png_base64,
                        'image/png',
                        basename(exportPackage.film_positives[idx].filename)
                      )
                    "
                  >
                    Film Positive (.png)
                  </button>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>

      <div class="inspector-column">
        <ExportPanel
          v-model:export-resolution="exportResolution"
          v-model:include-reg-marks="includeRegMarks"
          :active-color="activeShirtColor"
          :template-name="activeTemplateName"
          :visible-layers="visibleInkLayers"
          :design-scale="designScale"
          :export-package="exportPackage"
          :exporting="exporting"
          :busy="busy"
          :error-message="errorMessage"
          @build-export="handlePrepareExport"
          @download-zip="
            exportPackage &&
              downloadBase64File(
                exportPackage.zip_base64,
                'application/zip',
                exportPackage.zip_filename
              )
          "
          @download-file="downloadBase64File($event.base64, $event.mimeType, $event.filename)"
          @download-spec="
            exportPackage &&
              downloadTextFile(exportPackage.spec_sheet_text, exportPackage.spec_filename)
          "
          @back-refine="goToStep(3)"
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

.workspace-step1 {
  grid-template-columns: 360px minmax(0, 1fr);
}

.workspace-step2 {
  grid-template-columns: minmax(0, 1fr) 360px;
}

.workspace-step3 {
  grid-template-columns: minmax(0, 1fr) 380px;
}

.workspace-step4 {
  grid-template-columns: minmax(0, 1fr) 400px;
}

.stage-column {
  border-right: 1px solid var(--rule-strong);
  position: sticky;
  top: 54px;
  background: var(--paper);
}

.workspace-step4 .stage-column {
  position: static;
}

.workspace-step4 .inspector-column {
  position: sticky;
  top: 54px;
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

/* Step 4 Separation Plates Proof Grid */
.plates-proof-section {
  border-top: 1px solid var(--rule-strong);
  padding: 20px 24px 28px;
  background: var(--paper);
}

.proof-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 14px;
}

.proof-head h2 {
  margin: 0;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.proof-head span {
  font-size: 11px;
  color: var(--ink-muted);
}

.plates-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 14px;
}

.plate-pair-card {
  border: 1px solid var(--rule);
  background: var(--surface-tint);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.plate-pair-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
}

.plate-title {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.swatch-sq {
  width: 11px;
  height: 11px;
  border: 1px solid rgba(0, 0, 0, 0.25);
  flex-shrink: 0;
}

.cmyk-tag {
  font-size: 10px;
  color: var(--ink-muted);
}

.plate-pair-thumbs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.plate-thumb-col {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.plate-thumb-box {
  aspect-ratio: 1 / 1;
  border: 1px solid var(--rule);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 6px;
}

.plate-thumb-box.checker {
  background-color: #f3f2ee;
  background-image:
    linear-gradient(45deg, #dfddd7 25%, transparent 25%),
    linear-gradient(-45deg, #dfddd7 25%, transparent 25%),
    linear-gradient(45deg, transparent 75%, #dfddd7 75%),
    linear-gradient(-45deg, transparent 75%, #dfddd7 75%);
  background-size: 14px 14px;
  background-position: 0 0, 0 7px, 7px -7px, -7px 0;
}

.plate-thumb-box img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}

.plate-dl-btn {
  padding: 6px 8px;
  border: 1px solid var(--rule-strong);
  background: var(--paper);
  color: var(--ink);
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  transition: background-color var(--transition), color var(--transition);
}

.plate-dl-btn:hover {
  background: var(--ink);
  color: var(--paper);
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
  .workspace-step3,
  .workspace-step4 {
    grid-template-columns: 1fr;
  }

  .stage-column,
  .workspace-step4 .inspector-column {
    position: static;
  }

  .stage-column {
    border-right: none;
    border-bottom: 1px solid var(--rule-strong);
  }
}
</style>
