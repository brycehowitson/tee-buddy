<script setup>
import { computed, onMounted, ref } from 'vue'
import TemplateSelector from './components/TemplateSelector.vue'
import DesignControls from './components/DesignControls.vue'
import ShirtCompositor from './components/ShirtCompositor.vue'
import {
  fetchHealth,
  fetchTemplates,
  generateDesign,
  validateDesignPrompt,
} from './services/api'

const health = ref(null)
const templates = ref([])
const shirtColors = ref([])

const selectedTemplateId = ref('retro-80s')
const selectedColorId = ref('black')
const customHex = ref('')
const topic = ref('')
const shirtText = ref('')
const artNotes = ref('')
const imageSize = ref('1K')
const maxInkColors = ref(0)
const inkColors = ref(['#f8fafc', '#f97316', '#38bdf8'])

const activeShirtColor = computed(() => {
  if (customHex.value) {
    return { id: 'custom', name: customHex.value, hex: customHex.value }
  }
  return (
    shirtColors.value.find((c) => c.id === selectedColorId.value) || {
      id: 'black',
      name: 'Jet Black',
      hex: '#18181b',
    }
  )
})

const validating = ref(false)
const generating = ref(false)
const validation = ref(null)
const errorMessage = ref('')
const designPngBase64 = ref('')
const designMeta = ref(null)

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

function handleUseExample(tpl) {
  selectedTemplateId.value = tpl.id
  topic.value = tpl.example_topic
  shirtText.value = tpl.example_text
  if (tpl.recommended_shirts?.length) {
    selectedColorId.value = tpl.recommended_shirts[0]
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
    const res = await generateDesign({
      template_id: selectedTemplateId.value,
      topic: topic.value,
      shirt_text: shirtText.value,
      art_direction_notes: artNotes.value,
      image_size: imageSize.value,
      shirt_color_name: activeShirtColor.value.name,
      shirt_color_hex: activeShirtColor.value.hex,
      max_ink_colors: maxInkColors.value,
      ink_colors: maxInkColors.value > 0 ? inkColors.value.slice(0, maxInkColors.value) : [],
    })
    validation.value = res.validation
    if (res.approved && res.design_png_base64) {
      designPngBase64.value = res.design_png_base64
      designMeta.value = {
        model_used: res.model_used,
        native_rgba_used: res.native_rgba_used,
        width: res.width,
        height: res.height,
        prompt_used: res.prompt_used,
      }
    }
  } catch (err) {
    errorMessage.value = err.message
  } finally {
    generating.value = false
  }
}
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-mark">T</div>
        <div>
          <h1>Tee-Buddy Studio</h1>
          <p>Google Cloud Vertex AI · ADK Agent · In-Browser RGBA Compositor</p>
        </div>
      </div>

      <div v-if="health" class="status-pills">
        <span class="pill">Project: <strong>{{ health.project_id || 'unset' }}</strong></span>
        <span class="pill">Gate: <strong>{{ health.models?.decision }}</strong></span>
        <span class="pill">Image: <strong>{{ health.models?.image }}</strong></span>
      </div>
    </header>

    <main class="studio-grid">
      <div class="stack">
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
      </div>

      <ShirtCompositor
        v-model:custom-hex="customHex"
        :shirt-colors="shirtColors"
        :selected-color-id="selectedColorId"
        :design-png-base64="designPngBase64"
        :generating="generating"
        :meta="designMeta"
        @select-color="selectedColorId = $event"
      />
    </main>
  </div>
</template>
