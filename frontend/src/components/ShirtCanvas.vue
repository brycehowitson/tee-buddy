<script>
// Module-level cache so switching between Step 1 and Step 2 never re-decodes PSD layers
let cachedLayersPromise = null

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
  const isOpaqueLumaMatte = d[3] >= 250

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

function getPsdMockupLayers() {
  if (!cachedLayersPromise) {
    cachedLayersPromise = Promise.all([
      loadOptionalImage('/images/shirt-white.png'),
      loadOptionalImage('/images/shirt-shadows.png'),
      loadOptionalImage('/images/shirt-highlights.png'),
      loadOptionalImage('/images/displacement.png'),
    ]).then(([rawMask, shadows, highlights, displacement]) => {
      const psdMode = Boolean(rawMask && shadows)
      let width = 760
      let height = 760
      let mask = null

      if (psdMode) {
        const maxDim = 1200
        const srcW = rawMask.naturalWidth || 1000
        const srcH = rawMask.naturalHeight || 1000
        const scale = Math.min(1, maxDim / Math.max(srcW, srcH))
        width = Math.round(srcW * scale)
        height = Math.round(srcH * scale)
        mask = createAlphaMaskCanvas(rawMask, width, height)
      }

      return {
        psdMode,
        hasDisplacement: Boolean(displacement),
        width,
        height,
        mask,
        shadows,
        highlights,
        displacement,
      }
    })
  }
  return cachedLayersPromise
}
</script>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'

const props = defineProps({
  activeColor: { type: Object, required: true },
  designPngBase64: { type: String, default: '' },
  layers: { type: Array, default: () => [] },
  designScale: { type: Number, default: 72 },
  designOffsetX: { type: Number, default: 0 },
  designOffsetY: { type: Number, default: 0 },
  blendInk: { type: Boolean, default: true },
  wrinkleWarp: { type: Boolean, default: true },
  previewZoom: { type: Number, default: 1 },
  generating: { type: Boolean, default: false },
  statusMessage: { type: String, default: '' },
  compact: { type: Boolean, default: false },
})

const emit = defineEmits(['layers-ready'])

const canvasRef = ref(null)
let mockupLayers = null
let loadedDesignImg = null
const decodedLayerCache = new Map()

const canvasZoomStyle = computed(() => ({
  transform: `scale(${props.previewZoom})`,
  transformOrigin: '50% 44%',
}))

function isLightHex(hex) {
  const clean = (hex || '').replace('#', '')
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

  if (!mockupLayers?.displacement || !props.wrinkleWarp) {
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

function getActiveArtworkSource() {
  if (props.layers.length > 0) {
    const visibleImgs = props.layers
      .filter((layer) => layer.visible !== false && layer.png_base64)
      .map((layer) => decodedLayerCache.get(layer.png_base64))
      .filter(Boolean)

    if (!visibleImgs.length) return null

    const cw = visibleImgs[0].naturalWidth || visibleImgs[0].width || 1024
    const ch = visibleImgs[0].naturalHeight || visibleImgs[0].height || 1024
    const composite = document.createElement('canvas')
    composite.width = cw
    composite.height = ch
    const cCtx = composite.getContext('2d')
    for (const img of visibleImgs) {
      cCtx.drawImage(img, 0, 0, cw, ch)
    }
    return composite
  }

  return loadedDesignImg
}

function renderPsdMockup(ctx, w, h, color) {
  ctx.fillStyle = '#ecebe7'
  ctx.fillRect(0, 0, w, h)

  const shirtLayer = document.createElement('canvas')
  shirtLayer.width = w
  shirtLayer.height = h
  const sCtx = shirtLayer.getContext('2d')
  sCtx.drawImage(mockupLayers.mask, 0, 0, w, h)
  sCtx.globalCompositeOperation = 'source-in'
  sCtx.fillStyle = color.hex
  sCtx.fillRect(0, 0, w, h)

  const printZoneWidth = w * 0.27
  const printCenterX = w * 0.5 + props.designOffsetX
  const printCenterY = h * 0.44 + props.designOffsetY

  const artSource = getActiveArtworkSource()
  if (artSource) {
    const targetW = printZoneWidth * (props.designScale / 100)
    const srcW = artSource.naturalWidth || artSource.width || 1
    const srcH = artSource.naturalHeight || artSource.height || srcW
    const targetH = targetW * (srcH / srcW)
    const drawX = printCenterX - targetW / 2
    const drawY = printCenterY - targetH / 2

    const artCanvas = createDisplacedArtworkCanvas(
      artSource,
      drawX,
      drawY,
      targetW,
      targetH,
      w,
      h
    )

    sCtx.save()
    sCtx.globalCompositeOperation = 'source-atop'
    if (props.blendInk) {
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

  if (!loadedDesignImg && props.layers.length === 0) {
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
  bodyGrad.addColorStop(0, color.shadow || '#09090b')
  bodyGrad.addColorStop(0.28, color.hex)
  bodyGrad.addColorStop(0.5, color.highlight || color.hex)
  bodyGrad.addColorStop(0.75, color.hex)
  bodyGrad.addColorStop(1, color.shadow || '#09090b')
  ctx.fillStyle = bodyGrad
  ctx.fillRect(0, 0, w, h)
  ctx.restore()

  const printZoneWidth = w * 0.34
  const printCenterX = w * 0.5 + props.designOffsetX
  const printCenterY = h * 0.43 + props.designOffsetY

  const artSource = getActiveArtworkSource()
  if (artSource) {
    const targetW = printZoneWidth * (props.designScale / 100)
    const srcW = artSource.naturalWidth || artSource.width || 1
    const srcH = artSource.naturalHeight || artSource.height || srcW
    const targetH = targetW * (srcH / srcW)
    const drawX = printCenterX - targetW / 2
    const drawY = printCenterY - targetH / 2

    ctx.save()
    traceShirtPath(ctx, w, h)
    ctx.clip()
    if (props.blendInk) {
      const light = isLightHex(color.hex)
      ctx.globalCompositeOperation = light ? 'multiply' : 'source-over'
      ctx.globalAlpha = light ? 0.94 : 0.92
    }
    ctx.drawImage(artSource, drawX, drawY, targetW, targetH)
    ctx.restore()
  } else if (!loadedDesignImg && props.layers.length === 0) {
    drawPrintGuide(ctx, printCenterX, printCenterY, printZoneWidth * 0.82, isLightHex(color.hex))
  }
}

function renderCanvas() {
  const canvas = canvasRef.value
  if (!canvas || !mockupLayers) return
  const ctx = canvas.getContext('2d')
  const w = canvas.width
  const h = canvas.height
  ctx.clearRect(0, 0, w, h)

  if (mockupLayers.psdMode) {
    renderPsdMockup(ctx, w, h, props.activeColor)
  } else {
    renderVectorFallback(ctx, w, h, props.activeColor)
  }
}

function loadDesignImage(b64) {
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

function ensureLayersDecoded(layerList) {
  let needsAsyncLoad = false
  for (const layer of layerList || []) {
    if (!layer?.png_base64 || decodedLayerCache.has(layer.png_base64)) continue
    needsAsyncLoad = true
    const key = layer.png_base64
    const img = new Image()
    img.onload = () => {
      decodedLayerCache.set(key, img)
      renderCanvas()
    }
    img.src = `data:image/png;base64,${key}`
  }
  if (!needsAsyncLoad) {
    renderCanvas()
  }
}

function downloadCompositePreview() {
  const canvas = canvasRef.value
  if (!canvas || (!props.designPngBase64 && props.layers.length === 0)) return
  const link = document.createElement('a')
  link.href = canvas.toDataURL('image/png')
  link.download = `tee-buddy-2001-${props.activeColor.id}.png`
  link.click()
}

function downloadVisibleArtworkPng() {
  if (props.layers.length > 0) {
    const visibleImgs = props.layers
      .filter((layer) => layer.visible !== false && layer.png_base64)
      .map((layer) => decodedLayerCache.get(layer.png_base64))
      .filter(Boolean)

    if (!visibleImgs.length) return
    const cw = visibleImgs[0].naturalWidth || visibleImgs[0].width || 1024
    const ch = visibleImgs[0].naturalHeight || visibleImgs[0].height || 1024
    const outCanvas = document.createElement('canvas')
    outCanvas.width = cw
    outCanvas.height = ch
    const outCtx = outCanvas.getContext('2d')
    for (const img of visibleImgs) {
      outCtx.drawImage(img, 0, 0, cw, ch)
    }
    const link = document.createElement('a')
    link.href = outCanvas.toDataURL('image/png')
    link.download = 'tee-buddy-artwork-rgba.png'
    link.click()
    return
  }

  if (!props.designPngBase64) return
  const link = document.createElement('a')
  link.href = `data:image/png;base64,${props.designPngBase64}`
  link.download = 'tee-buddy-artwork-rgba.png'
  link.click()
}

function getCompositePreviewBase64() {
  const canvas = canvasRef.value
  if (!canvas || (!props.designPngBase64 && props.layers.length === 0)) return ''
  return canvas.toDataURL('image/png').split(',')[1] || ''
}

defineExpose({ downloadCompositePreview, downloadVisibleArtworkPng, getCompositePreviewBase64 })

watch(() => props.designPngBase64, loadDesignImage)

watch(
  () => props.layers,
  (nextLayers) => {
    ensureLayersDecoded(nextLayers)
  },
  { deep: true, immediate: true }
)

watch(
  [
    () => props.activeColor,
    () => props.designScale,
    () => props.designOffsetX,
    () => props.designOffsetY,
    () => props.blendInk,
    () => props.wrinkleWarp,
  ],
  renderCanvas
)

onMounted(async () => {
  mockupLayers = await getPsdMockupLayers()
  emit('layers-ready', {
    psdMode: mockupLayers.psdMode,
    hasDisplacement: mockupLayers.hasDisplacement,
  })
  if (canvasRef.value) {
    canvasRef.value.width = mockupLayers.width
    canvasRef.value.height = mockupLayers.height
  }
  if (props.layers.length > 0) {
    ensureLayersDecoded(props.layers)
  }
  if (props.designPngBase64) {
    loadDesignImage(props.designPngBase64)
  } else {
    renderCanvas()
  }
})
</script>

<template>
  <div class="canvas-stage" :class="{ compact }">
    <div v-if="generating || statusMessage" class="print-progress-bar" aria-hidden="true" />
    <canvas
      ref="canvasRef"
      width="760"
      height="760"
      class="shirt-canvas"
      :style="canvasZoomStyle"
    />
    <div v-if="generating || statusMessage" class="generating-badge" role="status">
      {{ statusMessage || 'Generating transparent RGBA print...' }}
    </div>
  </div>
</template>

<style scoped>
.canvas-stage {
  position: relative;
  width: 100%;
  background: var(--cyclorama);
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  height: calc(100vh - 102px);
  min-height: 520px;
  max-height: 860px;
}

.canvas-stage.compact {
  height: auto;
  min-height: 0;
  aspect-ratio: 1 / 1;
  max-height: 360px;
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
  white-space: nowrap;
  z-index: 5;
}

@media (max-width: 960px) {
  .canvas-stage {
    height: auto;
    min-height: 0;
    aspect-ratio: 1 / 1;
    max-height: 540px;
  }
}
</style>
