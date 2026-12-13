<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import TemplateSelector from './components/TemplateSelector.vue'
import DesignControls from './components/DesignControls.vue'
import ShirtCanvas from './components/ShirtCanvas.vue'
import ColorWall from './components/ColorWall.vue'
import PreviewPanel from './components/PreviewPanel.vue'
import RefinementPanel from './components/RefinementPanel.vue'
import ExportPanel from './components/ExportPanel.vue'
import AiConsole from './components/AiConsole.vue'
import {
  fetchHealth,
  fetchTemplates,
  generateDesign,
  recolorLayer,
  separateLayers,
  upscaleLayers,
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

// Step 4 NB3 upscale export state
const exportResolution = ref('4K')
const exporting = ref(false)
const exportingProgress = ref('')
const upscaledExport = ref(null)

const exportCanvasRef = ref(null)

const validating = ref(false)
const generating = ref(false)
const separating = ref(false)
const recoloringIndex = ref(-1)
const validation = ref(null)
const validationCheckId = ref(0)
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
    return exportingProgress.value || `Upscaling ink layers to ${exportResolution.value} via Nano Banana 3...`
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

// Layer pixel/visibility edits clear upscaledExport explicitly; garment color and placement only affect the canvas preview
watch(exportResolution, () => {
  upscaledExport.value = null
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

function downloadBase64File(base64, mimeType, filename) {
  if (!base64) return
  const link = document.createElement('a')
  link.href = `data:${mimeType};base64,${base64}`
  link.download = filename
  link.click()
}

let consoleSeq = 0
const consoleOpen = ref(false)
const consoleEntries = ref([])

function formatClock() {
  return new Date().toTimeString().slice(0, 8)
}

function startConsoleEntry(fields) {
  const id = ++consoleSeq
  const startedAt = performance.now()
  consoleEntries.value.push({
    id,
    timestamp: formatClock(),
    step: fields.step || 'AI',
    title: fields.title || '',
    model: fields.model || '',
    endpoint: fields.endpoint || '',
    status: 'running',
    durationMs: null,
    config: fields.config || '',
    prompt: fields.prompt || '',
    responseSummary: '',
    error: '',
  })
  return { id, startedAt }
}

function finishConsoleEntry(token, patch) {
  const durationMs = performance.now() - token.startedAt
  consoleEntries.value = consoleEntries.value.map((entry) =>
    entry.id === token.id ? { ...entry, ...patch, durationMs } : entry
  )
}

function insertConsoleEntryBefore(targetId, fields) {
  const id = ++consoleSeq
  const entry = {
    id,
    timestamp: formatClock(),
    durationMs: null,
    config: '',
    prompt: '',
    responseSummary: '',
    error: '',
    ...fields,
  }
  const idx = consoleEntries.value.findIndex((item) => item.id === targetId)
  if (idx === -1) {
    consoleEntries.value.push(entry)
  } else {
    const copy = [...consoleEntries.value]
    copy.splice(idx, 0, entry)
    consoleEntries.value = copy
  }
}

function formatDecisionSummary(decision) {
  const parts = [`Score ${decision.score}/10`, `Stage: ${decision.stage}`]
  const checks = decision.checks || {}
  const keys = Object.keys(checks)
  if (keys.length) {
    const probs = keys
      .map((k) => `${k.replace(/_/g, ' ')}=${Math.round(checks[k] * 100)}%`)
      .join(', ')
    parts.push(probs)
  }
  if (decision.reasoning) parts.push(decision.reasoning)
  return parts.join(' · ')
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
  const rawInput = `Selected T-Shirt Style: ${activeTemplateName.value || selectedTemplateId.value}\nTopic / Visual Description: ${topic.value.trim() || '(empty)'}\nShirt Text: ${shirtText.value.trim() || '(none)'}\nArt Direction Notes: ${artNotes.value.trim() || '(none)'}`
  const token = startConsoleEntry({
    step: 'CHECK',
    title: 'Validate Prompt Gate',
    model: health.value?.models?.decision || 'gemini-decision-1',
    endpoint: 'POST /api/validate',
    config: `template=${selectedTemplateId.value}`,
    prompt: rawInput,
  })
  try {
    const res = await validateDesignPrompt({
      template_id: selectedTemplateId.value,
      topic: topic.value,
      shirt_text: shirtText.value,
      art_direction_notes: artNotes.value,
    })
    validation.value = res
    validationCheckId.value += 1
    finishConsoleEntry(token, {
      model: res.stage || health.value?.models?.decision || 'gemini-decision-1',
      prompt: res.input_sent || rawInput,
      status: res.approved ? 'ok' : 'blocked',
      responseSummary: formatDecisionSummary(res),
    })
  } catch (err) {
    errorMessage.value = err.message
    finishConsoleEntry(token, { status: 'error', error: err.message })
  } finally {
    validating.value = false
  }
}

async function handleGenerate() {
  generating.value = true
  errorMessage.value = ''
  const requestedInks = inkColors.value.slice(0, maxInkColors.value)
  const token = startConsoleEntry({
    step: 'GENERATE',
    title: 'Generate 1K Artwork',
    model: health.value?.models?.image || 'gemini-nano-banana-3',
    endpoint: 'POST /api/generate',
    config: `response_format={background:"transparent", image_size:"1K", mime_type:"image/png"} | inks=[${requestedInks.join(', ')}] | ground=${activeShirtColor.value.name} (${activeShirtColor.value.hex})`,
    prompt: 'Evaluating decision gate and composing NB3 prompt...',
  })
  try {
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

    if (res.validation) {
      insertConsoleEntryBefore(token.id, {
        step: 'CHECK',
        title: 'Pre-Generation Decision Gate',
        model: res.validation.stage || health.value?.models?.decision || 'gemini-decision-1',
        endpoint: 'POST /api/generate (gate)',
        status: res.validation.approved ? 'ok' : 'blocked',
        config: `template=${selectedTemplateId.value}`,
        prompt: res.validation.input_sent || `Topic: ${topic.value.trim()}`,
        responseSummary: formatDecisionSummary(res.validation),
      })
    }

    if (res.approved && res.design_png_base64) {
      designPngBase64.value = res.design_png_base64
      generationInteractionId.value = res.interaction_id || ''
      generatedInkColors.value = res.ink_colors?.length ? res.ink_colors : requestedInks
      inkLayers.value = []
      layerMethod.value = ''
      layerNote.value = ''
      upscaledExport.value = null
      designMeta.value = {
        model_used: res.model_used,
        native_rgba_used: res.native_rgba_used,
        width: res.width,
        height: res.height,
        prompt_used: res.prompt_used,
      }
      finishConsoleEntry(token, {
        model: res.model_used || 'gemini-nano-banana-3',
        status: 'ok',
        config: `response_format={background:"transparent", image_size:"1K", mime_type:"image/png"} | inks=[${generatedInkColors.value.join(', ')}]${res.interaction_id ? ` | interaction_id=${res.interaction_id}` : ''}`,
        prompt: res.prompt_used || '',
        responseSummary: `${res.width}×${res.height} · ${res.native_rgba_used ? 'Native RGBA alpha' : 'Chroma stripped to RGBA'}`,
      })
      currentStep.value = 2
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } else {
      finishConsoleEntry(token, {
        status: 'blocked',
        prompt: '',
        responseSummary:
          'Skipped Nano Banana 3 image call — blocked by decision gate (0 image tokens spent).',
      })
      if (currentStep.value !== 1) {
        currentStep.value = 1
        window.scrollTo({ top: 0, behavior: 'smooth' })
        await nextTick()
      }
      validationCheckId.value += 1
    }
  } catch (err) {
    errorMessage.value = err.message
    finishConsoleEntry(token, { status: 'error', prompt: '', error: err.message })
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
  const inks = generatedInkColors.value.length
    ? generatedInkColors.value
    : inkColors.value.slice(0, maxInkColors.value)
  const token = startConsoleEntry({
    step: 'LAYERS',
    title: inks.length === 1 ? 'Prepare Single Ink Layer' : `Separate ${inks.length} Ink Layers`,
    model: health.value?.models?.image || 'gemini-nano-banana-3',
    endpoint: 'POST /api/separate-layers',
    config: `inks=[${inks.join(', ')}]${generationInteractionId.value ? ` | previous_interaction_id=${generationInteractionId.value}` : ''}`,
  })
  try {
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
    upscaledExport.value = null
    finishConsoleEntry(token, {
      model: res.model_used || 'gemini-nano-banana-3',
      status: 'ok',
      config: `inks=[${inks.join(', ')}] | method=${res.method}${res.previous_interaction_id_used ? ` | previous_interaction_id=${res.previous_interaction_id_used}` : ''}`,
      prompt:
        res.prompt_used ||
        '1-ink design — reused generated RGBA plate directly with no extra API call.',
      responseSummary: `Returned ${res.layers?.length || 0} registered ink layer(s) (${res.method})${res.note ? ` · ${res.note}` : ''}`,
    })
    currentStep.value = destinationStep
    if (destinationStep === 4) previewZoom.value = 1
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } catch (err) {
    errorMessage.value = err.message
    finishConsoleEntry(token, { status: 'error', error: err.message })
  } finally {
    separating.value = false
  }
}

function handleToggleLayer(index) {
  upscaledExport.value = null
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
  const prevId =
    target.interaction_id &&
    (target.source === 'single_ink' || target.source === 'nb3_recolor')
      ? target.interaction_id
      : null
  const token = startConsoleEntry({
    step: 'RECOLOR',
    title: `Recolor ${target.label}`,
    model: health.value?.models?.image || 'gemini-nano-banana-3',
    endpoint: 'POST /api/recolor-layer',
    config: `${target.hex} -> ${nextHex} | response_format={background:"transparent", image_size:"1K"}${prevId ? ` | previous_interaction_id=${prevId}` : ' | input=isolated_plate_png'}`,
  })
  try {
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

    upscaledExport.value = null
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
    finishConsoleEntry(token, {
      model: res.model_used || 'gemini-nano-banana-3',
      status: 'ok',
      config: `${target.hex} -> ${res.hex}${res.interaction_id ? ` | interaction_id=${res.interaction_id}` : ''}`,
      prompt: res.prompt_used || '',
      responseSummary: `${res.width}×${res.height} · ${res.native_rgba_used ? 'Native RGBA preserved' : 'Alpha restored'} · New HEX ${res.hex}`,
    })
  } catch (err) {
    errorMessage.value = err.message
    finishConsoleEntry(token, { status: 'error', error: err.message })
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

async function handleUpscaleExport() {
  if (!visibleInkLayers.value.length) {
    errorMessage.value = 'Show at least one ink layer before upscaling.'
    return
  }

  exporting.value = true
  errorMessage.value = ''

  const layersToUpscale = visibleInkLayers.value.map((layer) => ({
    index: layer.index,
    label: layer.label,
    hex: layer.hex,
    png_base64: layer.png_base64,
  }))

  const existingPartial =
    upscaledExport.value?.partial && upscaledExport.value.target_size === exportResolution.value
      ? upscaledExport.value
      : null
  const completedByIndex = new Map(
    (existingPartial?.layers || []).map((layer) => [layer.index, layer])
  )
  const methodsByIndex = { ...(existingPartial?.methods_by_index || {}) }
  let outW = existingPartial?.width || 0
  let outH = existingPartial?.height || 0
  let lastNote = existingPartial?.last_note || ''

  function buildUpscaledState(isPartial) {
    const orderedLayers = layersToUpscale
      .map((layer) => completedByIndex.get(layer.index))
      .filter(Boolean)
    const methods = new Set(Object.values(methodsByIndex))
    let aggregateMethod = 'lanczos_fallback'
    if (methods.size === 1 && methods.has('nb3_upscale')) {
      aggregateMethod = 'nb3_upscale'
    } else if (methods.has('nb3_upscale')) {
      aggregateMethod = 'mixed'
    }
    return {
      target_size: exportResolution.value,
      width: outW,
      height: outH,
      upscale_method: aggregateMethod,
      partial: isPartial,
      methods_by_index: { ...methodsByIndex },
      last_note: lastNote,
      note: isPartial
        ? `Completed ${orderedLayers.length} of ${layersToUpscale.length} ink layers. Retry to finish remaining plates.`
        : lastNote || null,
      layers: orderedLayers,
    }
  }

  // Send one visible plate per request so 4K RGBA payloads stay comfortably under Cloud Run's 32 MiB limit
  try {
    for (let i = 0; i < layersToUpscale.length; i++) {
      const layer = layersToUpscale[i]
      if (completedByIndex.has(layer.index)) continue

      exportingProgress.value = `Upscaling ${layer.label} (${i + 1}/${layersToUpscale.length}) to ${exportResolution.value} via Nano Banana 3...`

      const token = startConsoleEntry({
        step: 'UPSCALE',
        title: `Upscale ${layer.label} to ${exportResolution.value}`,
        model: health.value?.models?.image || 'gemini-nano-banana-3',
        endpoint: 'POST /api/upscale-layers',
        config: `layer=${layer.label} (${layer.hex}) | target_size=${exportResolution.value} | task="upscale" (image-only)`,
      })

      try {
        const res = await upscaleLayers({
          layers: [layer],
          target_size: exportResolution.value,
        })

        if (res.layers?.length) {
          completedByIndex.set(layer.index, res.layers[0])
        }
        if (res.upscale_method) {
          methodsByIndex[layer.index] = res.upscale_method
        }
        outW = res.width || outW
        outH = res.height || outH
        if (res.note) {
          lastNote = res.note
        }

        const cfg = res.task_config || {}
        finishConsoleEntry(token, {
          model: res.model_used || health.value?.models?.image || 'gemini-nano-banana-3',
          status: 'ok',
          config: `input=${cfg.input_mode || 'image_only'} | generation_config=${JSON.stringify(cfg.generation_config || { image_config: { task: 'upscale' } })} | response_format=${JSON.stringify(cfg.response_format || { type: 'image', image_size: exportResolution.value })}`,
          prompt:
            'Direct upsampling (task="upscale") executed with image-only input per NB3 schema — no text prompt appended.',
          responseSummary: `${layer.label} @ ${res.width}×${res.height} via ${res.upscale_method}${res.note ? ` · ${res.note}` : ''}`,
        })
      } catch (err) {
        finishConsoleEntry(token, { status: 'error', error: err.message })
        if (completedByIndex.size > 0) {
          upscaledExport.value = buildUpscaledState(true)
        }
        errorMessage.value = `Failed upscaling ${layer.label} (${i + 1}/${layersToUpscale.length}): ${err.message}`
        return
      }
    }

    upscaledExport.value = buildUpscaledState(false)
  } finally {
    exporting.value = false
    exportingProgress.value = ''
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
          :title="designPngBase64 ? 'Upscale via NB3 & export' : 'Generate artwork first'"
          @click="goToStep(4)"
        >
          4. Export
        </button>
      </nav>

      <div class="masthead-right tabular">
        <span v-if="upscaledExport" class="spec-item">
          {{ upscaledExport.width }}×{{ upscaledExport.height }} RGBA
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
          :validation-check-id="validationCheckId"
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

    <!-- STEP 4: EXPORT (Composite Preview + NB3 Upscaled Ink Separations) -->
    <main v-else class="workspace workspace-step4">
      <div class="stage-column">
        <div class="stage-bar">
          <div class="garment-tag tabular">
            <strong>{{ activeShirtColor.name }}</strong>
            <span class="hex-readout">{{ activeShirtColor.hex.toUpperCase() }}</span>
          </div>
          <span class="stage-note tabular">
            {{
              upscaledExport
                ? `${upscaledExport.width}×${upscaledExport.height}`
                : '1K Draft'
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

        <section v-if="upscaledExport" class="plates-proof-section">
          <div class="proof-head tabular">
            <h2>Upscaled Ink Separations</h2>
            <span>{{ upscaledExport.width }}×{{ upscaledExport.height }} px</span>
          </div>

          <div class="plates-grid">
            <div
              v-for="layer in upscaledExport.layers"
              :key="`sep-proof-${layer.index}`"
              class="plate-card"
            >
              <div class="plate-header tabular">
                <span class="plate-title">
                  <span class="swatch-sq" :style="{ backgroundColor: layer.hex }" />
                  <strong>{{ layer.label }}</strong>
                </span>
                <span class="hex-readout">{{ layer.hex }}</span>
              </div>

              <div class="plate-thumb-box checker">
                <img
                  :src="`data:image/png;base64,${layer.png_base64}`"
                  :alt="`${layer.label} upscaled ink layer`"
                />
              </div>

              <button
                type="button"
                class="plate-dl-btn tabular"
                @click="downloadBase64File(layer.png_base64, 'image/png', layer.filename)"
              >
                Download PNG
              </button>
            </div>
          </div>
        </section>
      </div>

      <div class="inspector-column">
        <ExportPanel
          v-model:export-resolution="exportResolution"
          :active-color="activeShirtColor"
          :template-name="activeTemplateName"
          :visible-layers="visibleInkLayers"
          :upscaled-export="upscaledExport"
          :exporting="exporting"
          :busy="busy"
          :error-message="errorMessage"
          @upscale="handleUpscaleExport"
          @download-preview="exportCanvasRef?.downloadCompositePreview()"
          @download-layer="downloadBase64File($event.png_base64, 'image/png', $event.filename)"
          @back-refine="goToStep(3)"
          @edit-brief="goToStep(1)"
        />
      </div>
    </main>

    <AiConsole
      v-model:open="consoleOpen"
      :entries="consoleEntries"
      @clear="consoleEntries = []"
    />
  </div>
</template>

<style scoped>
.studio-page {
  min-height: 100vh;
  padding-bottom: 40px;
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
  grid-template-columns: minmax(0, 1fr) 380px;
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

/* Step 4 Upscaled Ink Separations Strip */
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
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}

.plate-card {
  border: 1px solid var(--rule);
  background: var(--surface-tint);
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.plate-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-size: 12px;
}

.plate-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.swatch-sq {
  width: 11px;
  height: 11px;
  border: 1px solid rgba(0, 0, 0, 0.25);
  flex-shrink: 0;
}

.plate-thumb-box {
  aspect-ratio: 1 / 1;
  border: 1px solid var(--rule);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 8px;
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
  padding: 7px 8px;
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
