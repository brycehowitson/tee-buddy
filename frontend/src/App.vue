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
const inkColors = ref(['#f7f7f5', '#c81e1e', '#e8b923'])

const validating = ref(false)
const generating = ref(false)
const validation = ref(null)
const errorMessage = ref('')
const designPngBase64 = ref('')
const designMeta = ref(null)

const activeShirtColor = computed(() => {
  if (customHex.value) {
    return { id: 'custom', name: customHex.value.toUpperCase(), hex: customHex.value }
  }
  return (
    shirtColors.value.find((c) => c.id === selectedColorId.value) || {
      id: 'black',
      name: 'Black',
      hex: '#161616',
    }
  )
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
  <div class="studio-page">
    <header class="masthead">
      <div class="masthead-left">
        <span class="wordmark">TEE BUDDY</span>
        <span class="masthead-divider" aria-hidden="true">/</span>
        <span class="masthead-spec">Style 2001 Fine Jersey Print Studio</span>
      </div>

      <div class="masthead-right tabular">
        <span v-if="designMeta?.width" class="spec-item">
          {{ designMeta.width }}×{{ designMeta.height }} RGBA
        </span>
        <span class="spec-item">100% Cotton Blank</span>
      </div>
    </header>

    <main class="workspace">
      <div class="stage-column">
        <ShirtCompositor
          v-model:custom-hex="customHex"
          :shirt-colors="shirtColors"
          :selected-color-id="selectedColorId"
          :design-png-base64="designPngBase64"
          :generating="generating"
          :meta="designMeta"
          @select-color="selectedColorId = $event"
        />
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
  display: flex;
  align-items: center;
  justify-content: space-between;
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

.masthead-right {
  display: flex;
  align-items: center;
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
  grid-template-columns: minmax(0, 1.15fr) minmax(360px, 0.85fr);
  align-items: start;
}

.stage-column {
  border-right: 1px solid var(--rule-strong);
  position: sticky;
  top: 54px;
  background: var(--paper);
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

@media (max-width: 980px) {
  .workspace {
    grid-template-columns: 1fr;
  }

  .stage-column {
    position: static;
    border-right: none;
    border-bottom: 1px solid var(--rule-strong);
  }

  .masthead-spec,
  .masthead-divider {
    display: none;
  }
}
</style>
