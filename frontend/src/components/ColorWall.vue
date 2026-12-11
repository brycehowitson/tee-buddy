<script setup>
defineProps({
  shirtColors: { type: Array, required: true },
  selectedColorId: { type: String, required: true },
  customHex: { type: String, default: '' },
  activeHex: { type: String, default: '#161616' },
  subtitle: { type: String, default: 'Negative space ground' },
})

const emit = defineEmits(['select-color', 'update:customHex'])

function selectPresetColor(colorId) {
  emit('update:customHex', '')
  emit('select-color', colorId)
}
</script>

<template>
  <div class="swatch-section">
    <div class="dock-head">
      <span>Garment Color</span>
      <span v-if="subtitle" class="dock-sub">{{ subtitle }}</span>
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
          :value="activeHex"
          @input="emit('update:customHex', $event.target.value)"
        />
        <span>Custom</span>
      </label>
    </div>
  </div>
</template>

<style scoped>
.dock-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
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
</style>
