async function handleJson(res) {
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(data.detail || `Request failed with status ${res.status}`)
  }
  return data
}

export async function fetchHealth() {
  const res = await fetch('/health')
  return handleJson(res)
}

export async function fetchTemplates() {
  const res = await fetch('/api/templates')
  return handleJson(res)
}

export async function validateDesignPrompt(payload) {
  const res = await fetch('/api/validate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return handleJson(res)
}

export async function generateDesign(payload) {
  const res = await fetch('/api/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return handleJson(res)
}

export async function separateLayers(payload) {
  const res = await fetch('/api/separate-layers', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return handleJson(res)
}

export async function recolorLayer(payload) {
  const res = await fetch('/api/recolor-layer', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return handleJson(res)
}

export async function upscaleLayers(payload) {
  const res = await fetch('/api/upscale-layers', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return handleJson(res)
}
