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
const designScale = ref(72)
const designOffsetX = ref(0)
const designOffsetY = ref(0)
const previewZoom = ref(1)
const blendInk = ref(true)

const psdMode = ref(false)
const hasDisplacement = ref(false)
const wrinkleWarp = ref(true)

const mockupLayers = {
  background: null,
  mask: null,
  shadows: null,
  highlights: null,
  displacement: null,
}

let loadedDesignImg = null

const activeColor = computed(() => {
  if (props.customHex) {
    return {
      id: 'custom',
      name: props.customHex.toUpperCase(),
      hex: props.customHex,
      shadow: '#09090b',
      highlight: props.customHex,
    }
  }
  return (
    props.shirtColors.find((c) => c.id === props.selectedColorId) || {
      id: 'black',
      name: 'Black',
      hex: '#161616',
      shadow: '#070707',
      highlight: '#2d2d2d',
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
      const lum = d[i]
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
  return 0.299 * r + 0.587 * g + 0.114 * b > 150
}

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
      const lum = dispData[idx] / 255 - 0.5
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

function drawPrintGuide(ctx, cx, cy, boxSize, lightShirt) {
  ctx.save()
  ctx.setLineDash([5, 5])
  ctx.strokeStyle = lightShirt ? 'rgba(10, 10, 10, 0.22)' : 'rgba(255, 255, 255, 0.26)'
  ctx.lineWidth = 1.5
  ctx.strokeRect(cx - boxSize / 2, cy - boxSize / 2, boxSize, boxSize)
  ctx.fillStyle = lightShirt ? 'rgba(10, 10, 10, 0.45)' : 'rgba(255, 255, 255, 0.5)'
  ctx.font = '700 13px Archivo, Helvetica Neue, Helvetica, sans-serif'
  ctx.textAlign = 'center'
  ctx.fillText('CHEST PRINT AREA', cx, cy - 4)
  ctx.font = '400 12px Archivo, Helvetica Neue, Helvetica, sans-serif'
  ctx.fillText('Generate artwork to preview', cx, cy + 15)
  ctx.restore()
}

function renderPsdMockup(ctx, w, h, color) {
  if (mockupLayers.background) {
    ctx.drawImage(mockupLayers.background, 0, 0, w, h)
  } else {
    ctx.fillStyle = '#ecebe7'
    ctx.fillRect(0, 0, w, h)
  }

  const shirtLayer = document.createElement('canvas')
  shirtLayer.width = w
  shirtLayer.height = h
  const sCtx = shirtLayer.getContext('2d')
  sCtx.drawImage(mockupLayers.mask, 0, 0, w, h)
  sCtx.globalCompositeOperation = 'source-in'
  sCtx.fillStyle = color.hex
  sCtx.fillRect(0, 0, w, h)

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

  ctx.drawImage(shirtLayer, 0, 0)

  ctx.save()
  ctx.globalCompositeOperation = 'multiply'
  ctx.drawImage(mockupLayers.shadows, 0, 0, w, h)
  ctx.restore()

  if (mockupLayers.highlights) {
    ctx.save()
    ctx.globalCompositeOperation = 'screen'
    ctx.globalAlpha = 0.45
    ctx.drawImage(mockupLayers.highlights, 0, 0, w, h)
    ctx.restore()
  }

  if (!loadedDesignImg) {
    drawPrintGuide(ctx, printCenterX, printCenterY, printZoneWidth * 0.85, isLightHex(color.hex))
  }
}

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

function renderVectorFallback(ctx, w, h, color) {
  ctx.fillStyle = '#ecebe7'
  ctx.fillRect(0, 0, w, h)

  ctx.save()
  ctx.shadowColor = 'rgba(0, 0, 0, 0.14)'
  ctx.shadowBlur = 28
  ctx.shadowOffsetY = 14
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
  ctx.restore()

  const printZoneWidth = w * 0.34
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
  } else {
    drawPrintGuide(ctx, printCenterX, printCenterY, printZoneWidth * 0.82, isLightHex(color.hex))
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
  link.download = 'tee-buddy-artwork-rgba.png'
  link.click()
}

function downloadCompositePreview() {
  const canvas = canvasRef.value
  if (!canvas || !props.designPngBase64) return
  const link = document.createElement('a')
  link.href = canvas.toDataURL('image/png')
  link.download = `tee-buddy-2001-${activeColor.value.id}.png`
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
  <section class="compositor">
    <div class="stage-bar">
      <div class="garment-tag tabular">
        <strong>{{ activeColor.name }}</strong>
        <span class="hex-readout">{{ activeColor.hex.toUpperCase() }}</span>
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

    <div class="canvas-stage">
      <div v-if="generating" class="print-progress-bar" aria-hidden="true" />
      <canvas
        ref="canvasRef"
        width="760"
        height="760"
        class="shirt-canvas"
        :style="canvasZoomStyle"
      />
      <div v-if="generating" class="generating-badge" role="status">
        Generating transparent RGBA print...
      </div>
    </div>

    <div class="garment-dock">
      <div class="swatch-section">
        <div class="dock-head">
          <span>Garment Color</span>
          <span class="dock-sub">Instant preview · Negative space ground</span>
        </div>

        <div class="color-wall">
          <button
            v-for="color in shirtColors"
            :key="color.id"
            type="button"
            class="wall-swatch"
            :class="{ active: !customHex && color.id === selectedColorId }"
            :style="{ backgroundColor: color.hex }"
            :title="color.name"
            :aria-label="color.name"
            @click="selectPresetColor(color.id)"
          />
          <label class="wall-custom" :class="{ active: Boolean(customHex) }" title="Custom garment color">
            <input
              type="color"
              :value="activeColor.hex"
              @input="emit('update:customHex', $event.target.value)"
            />
            <span>Custom</span>
          </label>
        </div>
      </div>

      <div class="placement-section">
        <div class="sliders-grid tabular">
          <label class="slider-control">
            <span class="slider-label">
              <span>Zoom</span>
              <span>{{ previewZoom.toFixed(2) }}×</span>
            </span>
            <input v-model.number="previewZoom" type="range" min="1" max="2.75" step="0.05" />
          </label>

          <label class="slider-control">
            <span class="slider-label">
              <span>Artwork Scale</span>
              <span>{{ designScale }}%</span>
            </span>
            <input v-model.number="designScale" type="range" min="40" max="115" />
          </label>

          <label class="slider-control">
            <span class="slider-label">
              <span>Vertical</span>
              <span>{{ designOffsetY }}px</span>
            </span>
            <input v-model.number="designOffsetY" type="range" min="-90" max="90" />
          </label>

          <label class="slider-control">
            <span class="slider-label">
              <span>Horizontal</span>
              <span>{{ designOffsetX }}px</span>
            </span>
            <input v-model.number="designOffsetX" type="range" min="-60" max="60" />
          </label>
        </div>

        <div class="dock-footer">
          <div class="toggles">
            <label class="check-toggle">
              <input v-model="blendInk" type="checkbox" />
              <span>Ink Blend</span>
            </label>
            <label v-if="hasDisplacement" class="check-toggle">
              <input v-model="wrinkleWarp" type="checkbox" />
              <span>Wrinkle Warp</span>
            </label>
          </div>

          <div class="export-actions">
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              :disabled="!designPngBase64"
              @click="downloadDesignOnly"
            >
              Artwork PNG
            </button>
            <button
              type="button"
              class="btn btn-primary btn-sm"
              :disabled="!designPngBase64"
              @click="downloadCompositePreview"
            >
              Download Preview
            </button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.compositor {
  display: flex;
  flex-direction: column;
}

.stage-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 24px;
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

.canvas-stage {
  position: relative;
  width: 100%;
  background: var(--cyclorama);
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  aspect-ratio: 1 / 1;
  max-height: 620px;
}

.shirt-canvas {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
  transition: transform 180ms cubic-bezier(0.22, 1, 0.36, 1);
}

.print-progress-bar {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 3px;
  background: linear-gradient(90deg, transparent 0%, var(--ink) 50%, transparent 100%);
  background-size: 200% 100%;
  animation: sweep 1.1s linear infinite;
  z-index: 5;
}

@keyframes sweep {
  from {
    background-position: 200% 0;
  }
  to {
    background-position: -200% 0;
  }
}

.generating-badge {
  position: absolute;
  bottom: 16px;
  left: 50%;
  transform: translateX(-50%);
  padding: 8px 14px;
  background: var(--ink);
  color: var(--paper);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  z-index: 5;
}

.garment-dock {
  background: var(--paper);
  border-top: 1px solid var(--rule-strong);
}

.swatch-section {
  padding: 18px 24px;
  border-bottom: 1px solid var(--rule);
}

.dock-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 10px;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.dock-sub {
  font-size: 11px;
  font-weight: 400;
  text-transform: none;
  letter-spacing: 0;
  color: var(--ink-muted);
}

.color-wall {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}

.wall-swatch {
  width: 28px;
  height: 28px;
  padding: 0;
  border: 1px solid rgba(10, 10, 10, 0.22);
  border-radius: 0;
  transition: transform var(--transition);
}

.wall-swatch:hover {
  transform: translateY(-1px);
}

.wall-swatch.active {
  outline: 2px solid var(--ink);
  outline-offset: 2px;
}

.wall-custom {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 9px;
  border: 1px solid var(--rule-strong);
  background: var(--paper);
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  cursor: pointer;
}

.wall-custom.active {
  background: var(--ink);
  color: var(--paper);
}

.wall-custom input[type='color'] {
  width: 14px;
  height: 14px;
  padding: 0;
  border: none;
  background: transparent;
  cursor: pointer;
}

.placement-section {
  padding: 18px 24px 22px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.sliders-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

@media (max-width: 680px) {
  .sliders-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.slider-control {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.slider-label {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-secondary);
}

.dock-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding-top: 4px;
}

.toggles {
  display: flex;
  align-items: center;
  gap: 16px;
}

.check-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink);
  cursor: pointer;
}

.check-toggle input[type='checkbox'] {
  accent-color: var(--ink);
  width: 14px;
  height: 14px;
}

.export-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
