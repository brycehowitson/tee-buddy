<script setup>
import { computed, onMounted, ref, watch } from 'vue'

const props = defineProps({
  shirtColors: { type: Array, required: true },
  selectedColorId: { type: String, required: true },
  customHex: { type: String, default: '' },
  designPngBase64: { type: String, default: '' },
  generating: { type: Boolean, default: false },
  meta: { type: Object, default: null },
})

const emit = defineEmits(['select-color', 'update:customHex'])

const canvasRef = ref(null)
const designScale = ref(72) // percentage of print zone width
const designOffsetX = ref(0) // horizontal offset in px
const designOffsetY = ref(0) // vertical offset in px
const previewZoom = ref(1) // 1.0x full shirt -> 2.75x close-up on artwork
const blendInk = ref(true)

// PSD mockup layers (auto-detected from /mockup/*.png)
const psdMode = ref(false)
const hasDisplacement = ref(false)
const wrinkleWarp = ref(true)

const mockupLayers = {
  background: null,
  mask: null, // converted offscreen alpha-mask canvas
  shadows: null,
  highlights: null,
  displacement: null,
}

let loadedDesignImg = null

const activeColor = computed(() => {
  if (props.customHex) {
    return {
      id: 'custom',
      name: props.customHex,
      hex: props.customHex,
      shadow: '#09090b',
      highlight: props.customHex,
    }
  }
  return (
    props.shirtColors.find((c) => c.id === props.selectedColorId) || {
      id: 'black',
      name: 'Jet Black',
      hex: '#18181b',
      shadow: '#09090b',
      highlight: '#2f2f35',
    }
  )
})

const canvasZoomStyle = computed(() => ({
  transform: `scale(${previewZoom.value})`,
  transformOrigin: '50% 44%',
}))

function loadOptionalImage(url) {
  return new Promise((resolve) => {
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => resolve(img)
    img.onerror = () => resolve(null)
    img.src = url
  })
}

/**
 * Convert a black-and-white luma matte (like shirt-white.png) into an alpha-channel mask canvas.
 * If the image already has real transparency at the corners, keep its alpha as-is.
 */
function createAlphaMaskCanvas(img, w, h) {
  const c = document.createElement('canvas')
  c.width = w
  c.height = h
  const ctx = c.getContext('2d')
  ctx.drawImage(img, 0, 0, w, h)

  const imgData = ctx.getImageData(0, 0, w, h)
  const d = imgData.data
  const cornerAlpha = d[3]
  const isOpaqueLumaMatte = cornerAlpha >= 250

  if (isOpaqueLumaMatte) {
    for (let i = 0; i < d.length; i += 4) {
      const lum = d[i] // grayscale brightness -> alpha
      d[i] = 255
      d[i + 1] = 255
      d[i + 2] = 255
      d[i + 3] = lum
    }
    ctx.putImageData(imgData, 0, 0)
  }

  return c
}

async function detectPsdMockupLayers() {
  const [background, rawMask, shadows, highlights, displacement] = await Promise.all([
    loadOptionalImage('/images/shirt-background.png'),
    loadOptionalImage('/images/shirt-white.png'),
    loadOptionalImage('/images/shirt-shadows.png'),
    loadOptionalImage('/images/shirt-highlights.png'),
    loadOptionalImage('/images/displacement.png'),
  ])

  mockupLayers.background = background
  mockupLayers.shadows = shadows
  mockupLayers.highlights = highlights
  mockupLayers.displacement = displacement

  psdMode.value = Boolean(rawMask && shadows)
  hasDisplacement.value = Boolean(displacement)

  // Match canvas dimensions to the PSD mockup (capped at 1200px for snappy compositing)
  if (psdMode.value && canvasRef.value) {
    const maxDim = 1200
    const srcW = rawMask.naturalWidth || 1000
    const srcH = rawMask.naturalHeight || 1000
    const scale = Math.min(1, maxDim / Math.max(srcW, srcH))
    const cw = Math.round(srcW * scale)
    const ch = Math.round(srcH * scale)
    canvasRef.value.width = cw
    canvasRef.value.height = ch
    mockupLayers.mask = createAlphaMaskCanvas(rawMask, cw, ch)
  }

  renderCanvas()
}

function isLightHex(hex) {
  const clean = hex.replace('#', '')
  if (clean.length !== 6) return false
  const r = parseInt(clean.slice(0, 2), 16)
  const g = parseInt(clean.slice(2, 4), 16)
  const b = parseInt(clean.slice(4, 6), 16)
  const luminance = 0.299 * r + 0.587 * g + 0.114 * b
  return luminance > 150
}

/**
 * Apply a Photoshop-style displacement map so the printed artwork subtly bends
 * along real fabric folds from /mockup/displacement.png.
 */
function createDisplacedArtworkCanvas(designImg, drawX, drawY, targetW, targetH, w, h) {
  const artCanvas = document.createElement('canvas')
  artCanvas.width = w
  artCanvas.height = h
  const artCtx = artCanvas.getContext('2d')
  artCtx.drawImage(designImg, drawX, drawY, targetW, targetH)

  if (!mockupLayers.displacement || !wrinkleWarp.value) {
    return artCanvas
  }

  const dispCanvas = document.createElement('canvas')
  dispCanvas.width = w
  dispCanvas.height = h
  const dispCtx = dispCanvas.getContext('2d')
  dispCtx.drawImage(mockupLayers.displacement, 0, 0, w, h)

  const minX = Math.max(0, Math.floor(drawX - 16))
  const minY = Math.max(0, Math.floor(drawY - 16))
  const regionW = Math.min(w - minX, Math.ceil(targetW + 32))
  const regionH = Math.min(h - minY, Math.ceil(targetH + 32))
  if (regionW <= 0 || regionH <= 0) return artCanvas

  const srcData = artCtx.getImageData(minX, minY, regionW, regionH)
  const dispData = dispCtx.getImageData(minX, minY, regionW, regionH).data
  const outData = artCtx.createImageData(regionW, regionH)
  const strength = Math.max(4, Math.round(w * 0.008))

  for (let y = 0; y < regionH; y++) {
    for (let x = 0; x < regionW; x++) {
      const idx = (y * regionW + x) * 4
      const lum = dispData[idx] / 255 - 0.5 // -0.5 .. +0.5
      const sx = Math.min(regionW - 1, Math.max(0, Math.round(x + lum * strength)))
      const sy = Math.min(regionH - 1, Math.max(0, Math.round(y + lum * strength * 0.6)))
      const sIdx = (sy * regionW + sx) * 4
      outData.data[idx] = srcData.data[sIdx]
      outData.data[idx + 1] = srcData.data[sIdx + 1]
      outData.data[idx + 2] = srcData.data[sIdx + 2]
      outData.data[idx + 3] = srcData.data[sIdx + 3]
    }
  }

  artCtx.putImageData(outData, minX, minY)
  return artCanvas
}

function renderPsdMockup(ctx, w, h, color) {
  // Layer 1: Studio background
  if (mockupLayers.background) {
    ctx.drawImage(mockupLayers.background, 0, 0, w, h)
  } else {
    const bg = ctx.createRadialGradient(w * 0.5, h * 0.42, w * 0.08, w * 0.5, h * 0.5, w * 0.72)
    bg.addColorStop(0, '#2a303f')
    bg.addColorStop(1, '#12151d')
    ctx.fillStyle = bg
    ctx.fillRect(0, 0, w, h)
  }

  // Layer 2: Tinted shirt silhouette (using shirt-mask.png alpha)
  const shirtLayer = document.createElement('canvas')
  shirtLayer.width = w
  shirtLayer.height = h
  const sCtx = shirtLayer.getContext('2d')
  sCtx.drawImage(mockupLayers.mask, 0, 0, w, h)
  sCtx.globalCompositeOperation = 'source-in'
  sCtx.fillStyle = color.hex
  sCtx.fillRect(0, 0, w, h)

  // Layer 3: AI RGBA design clipped inside shirt mask
  const printZoneWidth = w * 0.27
  const printCenterX = w * 0.5 + designOffsetX.value
  const printCenterY = h * 0.44 + designOffsetY.value

  if (loadedDesignImg) {
    const targetW = printZoneWidth * (designScale.value / 100)
    const aspect = loadedDesignImg.naturalHeight / (loadedDesignImg.naturalWidth || 1)
    const targetH = targetW * aspect
    const drawX = printCenterX - targetW / 2
    const drawY = printCenterY - targetH / 2

    const artCanvas = createDisplacedArtworkCanvas(
      loadedDesignImg,
      drawX,
      drawY,
      targetW,
      targetH,
      w,
      h
    )

    sCtx.save()
    sCtx.globalCompositeOperation = 'source-atop'
    if (blendInk.value) {
      sCtx.globalAlpha = isLightHex(color.hex) ? 0.93 : 0.92
    }
    sCtx.drawImage(artCanvas, 0, 0)
    sCtx.restore()
  }

  // Draw colored shirt + artwork onto main canvas
  ctx.drawImage(shirtLayer, 0, 0)

  // Layer 4: Real photo shadows / folds (Multiply over BOTH shirt and artwork)
  ctx.save()
  ctx.globalCompositeOperation = 'multiply'
  ctx.drawImage(mockupLayers.shadows, 0, 0, w, h)
  ctx.restore()

  // Layer 5: Studio fabric highlights (Screen over BOTH shirt and artwork)
  if (mockupLayers.highlights) {
    ctx.save()
    ctx.globalCompositeOperation = 'screen'
    ctx.globalAlpha = 0.45
    ctx.drawImage(mockupLayers.highlights, 0, 0, w, h)
    ctx.restore()
  }

  // Guide box before a design is generated
  if (!loadedDesignImg) {
    drawPrintGuide(ctx, printCenterX, printCenterY, printZoneWidth * 0.82)
  }
}

/* ---------- Fallback Built-In Vector Shirt (used when /mockup/*.png is not present) ---------- */

function traceShirtPath(ctx, w, h) {
  ctx.beginPath()
  ctx.moveTo(w * 0.39, h * 0.12)
  ctx.quadraticCurveTo(w * 0.5, h * 0.195, w * 0.61, h * 0.12)
  ctx.lineTo(w * 0.75, h * 0.165)
  ctx.lineTo(w * 0.91, h * 0.34)
  ctx.lineTo(w * 0.79, h * 0.445)
  ctx.lineTo(w * 0.71, h * 0.365)
  ctx.quadraticCurveTo(w * 0.705, h * 0.65, w * 0.715, h * 0.89)
  ctx.quadraticCurveTo(w * 0.5, h * 0.915, w * 0.285, h * 0.89)
  ctx.quadraticCurveTo(w * 0.295, h * 0.65, w * 0.29, h * 0.365)
  ctx.lineTo(w * 0.21, h * 0.445)
  ctx.lineTo(w * 0.09, h * 0.34)
  ctx.lineTo(w * 0.25, h * 0.165)
  ctx.closePath()
}

function drawPrintGuide(ctx, cx, cy, boxSize) {
  ctx.save()
  ctx.setLineDash([6, 6])
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.24)'
  ctx.lineWidth = 1.5
  ctx.strokeRect(cx - boxSize / 2, cy - boxSize / 2, boxSize, boxSize)
  ctx.fillStyle = 'rgba(255, 255, 255, 0.45)'
  ctx.font = '500 14px -apple-system, BlinkMacSystemFont, Inter, sans-serif'
  ctx.textAlign = 'center'
  ctx.fillText('Your RGBA design will', cx, cy - 6)
  ctx.fillText('layer onto the shirt here', cx, cy + 14)
  ctx.restore()
}

function renderVectorFallback(ctx, w, h, color) {
  const bg = ctx.createRadialGradient(w * 0.5, h * 0.42, w * 0.08, w * 0.5, h * 0.5, w * 0.72)
  bg.addColorStop(0, '#262b38')
  bg.addColorStop(1, '#12151d')
  ctx.fillStyle = bg
  ctx.fillRect(0, 0, w, h)

  ctx.save()
  ctx.shadowColor = 'rgba(0, 0, 0, 0.55)'
  ctx.shadowBlur = 34
  ctx.shadowOffsetY = 16
  traceShirtPath(ctx, w, h)
  ctx.fillStyle = color.hex
  ctx.fill()
  ctx.restore()

  ctx.save()
  traceShirtPath(ctx, w, h)
  ctx.clip()

  const bodyGrad = ctx.createLinearGradient(w * 0.2, h * 0.2, w * 0.8, h * 0.85)
  bodyGrad.addColorStop(0, color.shadow)
  bodyGrad.addColorStop(0.28, color.hex)
  bodyGrad.addColorStop(0.5, color.highlight)
  bodyGrad.addColorStop(0.75, color.hex)
  bodyGrad.addColorStop(1, color.shadow)
  ctx.fillStyle = bodyGrad
  ctx.fillRect(0, 0, w, h)

  const folds = [
    { x: 0.35, width: 0.06, alpha: 0.11 },
    { x: 0.53, width: 0.05, alpha: 0.06 },
    { x: 0.65, width: 0.07, alpha: 0.12 },
  ]
  for (const fold of folds) {
    const fg = ctx.createLinearGradient(w * (fold.x - fold.width), 0, w * (fold.x + fold.width), 0)
    fg.addColorStop(0, 'rgba(0,0,0,0)')
    fg.addColorStop(0.5, `rgba(0,0,0,${fold.alpha})`)
    fg.addColorStop(1, 'rgba(0,0,0,0)')
    ctx.fillStyle = fg
    ctx.fillRect(0, h * 0.18, w, h * 0.75)
  }

  ctx.fillStyle = 'rgba(255,255,255,0.018)'
  for (let y = Math.floor(h * 0.12); y < h * 0.92; y += 4) {
    ctx.fillRect(0, y, w, 1)
  }

  ctx.strokeStyle = 'rgba(0,0,0,0.22)'
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.moveTo(w * 0.25, h * 0.165)
  ctx.quadraticCurveTo(w * 0.31, h * 0.27, w * 0.29, h * 0.365)
  ctx.moveTo(w * 0.75, h * 0.165)
  ctx.quadraticCurveTo(w * 0.69, h * 0.27, w * 0.71, h * 0.365)
  ctx.stroke()

  ctx.beginPath()
  ctx.moveTo(w * 0.39, h * 0.12)
  ctx.quadraticCurveTo(w * 0.5, h * 0.165, w * 0.61, h * 0.12)
  ctx.quadraticCurveTo(w * 0.5, h * 0.195, w * 0.39, h * 0.12)
  ctx.fillStyle = color.shadow
  ctx.fill()

  ctx.beginPath()
  ctx.moveTo(w * 0.375, h * 0.125)
  ctx.quadraticCurveTo(w * 0.5, h * 0.215, w * 0.625, h * 0.125)
  ctx.strokeStyle = 'rgba(0,0,0,0.25)'
  ctx.lineWidth = 6
  ctx.stroke()
  ctx.restore()

  const printZoneWidth = w * 0.36
  const printCenterX = w * 0.5 + designOffsetX.value
  const printCenterY = h * 0.43 + designOffsetY.value

  if (loadedDesignImg) {
    const targetW = printZoneWidth * (designScale.value / 100)
    const aspect = loadedDesignImg.naturalHeight / (loadedDesignImg.naturalWidth || 1)
    const targetH = targetW * aspect
    const drawX = printCenterX - targetW / 2
    const drawY = printCenterY - targetH / 2

    ctx.save()
    traceShirtPath(ctx, w, h)
    ctx.clip()

    if (blendInk.value) {
      const light = isLightHex(color.hex)
      ctx.globalCompositeOperation = light ? 'multiply' : 'source-over'
      ctx.globalAlpha = light ? 0.94 : 0.92
    }

    ctx.drawImage(loadedDesignImg, drawX, drawY, targetW, targetH)
    ctx.restore()

    ctx.save()
    traceShirtPath(ctx, w, h)
    ctx.clip()
    const sheen = ctx.createRadialGradient(w * 0.48, h * 0.36, w * 0.04, w * 0.5, h * 0.46, w * 0.36)
    sheen.addColorStop(0, 'rgba(255,255,255,0.07)')
    sheen.addColorStop(0.6, 'rgba(255,255,255,0.0)')
    sheen.addColorStop(1, 'rgba(0,0,0,0.14)')
    ctx.fillStyle = sheen
    ctx.fillRect(w * 0.28, h * 0.2, w * 0.44, h * 0.62)
    ctx.restore()
  } else {
    drawPrintGuide(ctx, printCenterX, printCenterY, printZoneWidth * 0.82)
  }
}

function renderCanvas() {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  const w = canvas.width
  const h = canvas.height
  ctx.clearRect(0, 0, w, h)

  if (psdMode.value) {
    renderPsdMockup(ctx, w, h, activeColor.value)
  } else {
    renderVectorFallback(ctx, w, h, activeColor.value)
  }
}

function selectPresetColor(colorId) {
  emit('update:customHex', '')
  emit('select-color', colorId)
}

function downloadDesignOnly() {
  if (!props.designPngBase64) return
  const link = document.createElement('a')
  link.href = `data:image/png;base64,${props.designPngBase64}`
  link.download = 'tee-buddy-design-rgba.png'
  link.click()
}

function downloadCompositePreview() {
  const canvas = canvasRef.value
  if (!canvas || !props.designPngBase64) return
  const link = document.createElement('a')
  link.href = canvas.toDataURL('image/png')
  link.download = `tee-buddy-preview-${activeColor.value.id}.png`
  link.click()
}

watch(
  () => props.designPngBase64,
  (b64) => {
    if (!b64) {
      loadedDesignImg = null
      renderCanvas()
      return
    }
    const img = new Image()
    img.onload = () => {
      loadedDesignImg = img
      renderCanvas()
    }
    img.src = `data:image/png;base64,${b64}`
  }
)

watch(
  [() => props.selectedColorId, () => props.customHex, designScale, designOffsetX, designOffsetY, blendInk, wrinkleWarp],
  renderCanvas
)

onMounted(detectPsdMockupLayers)
</script>

<template>
  <section class="panel preview-panel">
    <div class="panel-title">
      <span>3. Live In-Browser Shirt Preview</span>
      <div class="chips">
        <span class="mode-chip" :class="{ psd: psdMode }">
          {{ psdMode ? 'PSD Photo Mockup' : 'Built-In Mockup' }}
        </span>
        <span v-if="meta?.model_used" class="model-chip">
          {{ meta.model_used }} · {{ meta.native_rgba_used ? 'Native RGBA' : 'RGBA Converted' }}
        </span>
      </div>
    </div>

    <div class="canvas-stage">
      <canvas
        ref="canvasRef"
        width="720"
        height="760"
        class="shirt-canvas"
        :style="canvasZoomStyle"
      />
      <div class="zoom-bar">
        <button
          v-for="preset in [
            { label: '1× Fit', val: 1 },
            { label: '1.75× Chest', val: 1.75 },
            { label: '2.5× Detail', val: 2.5 },
          ]"
          :key="preset.val"
          type="button"
          class="zoom-btn"
          :class="{ active: Math.abs(previewZoom - preset.val) < 0.05 }"
          @click="previewZoom = preset.val"
        >
          {{ preset.label }}
        </button>
      </div>
      <div v-if="generating" class="loading-overlay">
        <div class="spinner" />
        <p>Generating transparent RGBA artwork...</p>
      </div>
    </div>

    <div class="controls-bar">
      <div class="control-group">
        <span class="control-label">Shirt Color (Instant · $0 AI cost · Sent as Negative Space)</span>
        <div class="color-row">
          <button
            v-for="color in shirtColors"
            :key="color.id"
            type="button"
            class="color-dot"
            :class="{ active: !customHex && color.id === selectedColorId }"
            :style="{ backgroundColor: color.hex }"
            :title="color.name"
            @click="selectPresetColor(color.id)"
          />
          <label class="custom-color" title="Pick any custom shirt color">
            <input type="color" :value="activeColor.hex" @input="emit('update:customHex', $event.target.value)" />
            <span>Custom</span>
          </label>
        </div>
      </div>

      <div class="sliders-row">
        <label class="slider-item">
          <span>Zoom ({{ previewZoom.toFixed(2) }}×)</span>
          <input v-model.number="previewZoom" type="range" min="1" max="2.75" step="0.05" />
        </label>

        <label class="slider-item">
          <span>Artwork Size ({{ designScale }}%)</span>
          <input v-model.number="designScale" type="range" min="40" max="115" />
        </label>

        <label class="slider-item">
          <span>Vertical ({{ designOffsetY }}px)</span>
          <input v-model.number="designOffsetY" type="range" min="-90" max="90" />
        </label>

        <label class="slider-item">
          <span>Horizontal ({{ designOffsetX }}px)</span>
          <input v-model.number="designOffsetX" type="range" min="-60" max="60" />
        </label>
      </div>

      <div class="toggles-row">
        <label class="toggle-item">
          <input v-model="blendInk" type="checkbox" />
          <span>Fabric Ink Blend</span>
        </label>

        <label v-if="hasDisplacement" class="toggle-item">
          <input v-model="wrinkleWarp" type="checkbox" />
          <span>Fabric Wrinkle Warp</span>
        </label>
      </div>

      <div class="download-row">
        <button
          type="button"
          class="btn btn-secondary"
          :disabled="!designPngBase64"
          @click="downloadDesignOnly"
        >
          Download Design Only (RGBA PNG)
        </button>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="!designPngBase64"
          @click="downloadCompositePreview"
        >
          Download Shirt Preview (PNG)
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.preview-panel {
  position: sticky;
  top: 20px;
}

.chips {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.mode-chip {
  font-size: 11px;
  font-weight: 500;
  color: var(--muted);
  background: var(--surface-2);
  border: 1px solid var(--border);
  padding: 3px 8px;
  border-radius: 999px;
}

.mode-chip.psd {
  color: #93c5fd;
  border-color: rgba(59, 130, 246, 0.4);
  background: rgba(59, 130, 246, 0.12);
}

.model-chip {
  font-size: 11px;
  font-weight: 500;
  color: #86efac;
  background: rgba(34, 197, 94, 0.12);
  padding: 3px 8px;
  border-radius: 999px;
}

.canvas-stage {
  position: relative;
  width: 100%;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid var(--border);
  background: #12151d;
}

.shirt-canvas {
  display: block;
  width: 100%;
  height: auto;
  transition: transform 0.16s ease-out;
}

.zoom-bar {
  position: absolute;
  bottom: 10px;
  right: 10px;
  display: flex;
  gap: 4px;
  padding: 4px;
  border-radius: 999px;
  background: rgba(15, 17, 23, 0.78);
  backdrop-filter: blur(6px);
  border: 1px solid rgba(255, 255, 255, 0.14);
}

.zoom-btn {
  padding: 4px 9px;
  border-radius: 999px;
  border: none;
  background: transparent;
  color: var(--muted);
  font-size: 11px;
  font-weight: 600;
}

.zoom-btn.active {
  background: var(--accent);
  color: #fff;
}

.loading-overlay {
  position: absolute;
  inset: 0;
  background: rgba(15, 17, 23, 0.78);
  backdrop-filter: blur(4px);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  font-size: 14px;
  color: var(--text);
}

.spinner {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 3px solid rgba(255, 255, 255, 0.16);
  border-top-color: var(--accent);
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.controls-bar {
  margin-top: 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.control-label {
  display: block;
  font-size: 12px;
  color: var(--muted);
  margin-bottom: 8px;
}

.color-row {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: center;
}

.color-dot {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  border: 2px solid rgba(255, 255, 255, 0.25);
  transition: transform 0.12s ease, box-shadow 0.12s ease;
}

.color-dot:hover {
  transform: scale(1.08);
}

.color-dot.active {
  border-color: #fff;
  box-shadow: 0 0 0 2px var(--accent);
}

.custom-color {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface-2);
  font-size: 12px;
  color: var(--muted);
  cursor: pointer;
}

.custom-color input[type='color'] {
  width: 18px;
  height: 18px;
  padding: 0;
  border: none;
  background: transparent;
  cursor: pointer;
}

.sliders-row {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
}

@media (max-width: 600px) {
  .sliders-row {
    grid-template-columns: 1fr;
  }
}

.slider-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--muted);
}

.toggles-row {
  display: flex;
  gap: 18px;
  flex-wrap: wrap;
}

.toggle-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--text);
  white-space: nowrap;
}

.download-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

@media (max-width: 560px) {
  .download-row {
    grid-template-columns: 1fr;
  }
}
</style>

