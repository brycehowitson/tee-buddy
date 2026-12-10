<script setup>
defineProps({
  templates: {
    type: Array,
    required: true,
  },
  selectedId: {
    type: String,
    required: true,
  },
})

const emit = defineEmits(['select', 'use-example'])
</script>

<template>
  <section class="spec-section">
    <div class="section-head">
      <h2>Print Style</h2>
      <span class="count tabular">{{ templates.length }} archive styles</span>
    </div>

    <div class="style-matrix" role="radiogroup" aria-label="Print style">
      <div
        v-for="tpl in templates"
        :key="tpl.id"
        role="radio"
        tabindex="0"
        :aria-checked="tpl.id === selectedId"
        class="style-cell"
        :class="{ active: tpl.id === selectedId }"
        @click="emit('select', tpl.id)"
        @keydown.enter.prevent="emit('select', tpl.id)"
        @keydown.space.prevent="emit('select', tpl.id)"
      >
        <div class="style-top">
          <span class="style-name">{{ tpl.name }}</span>
          <span class="tone-bars" aria-hidden="true">
            <span class="tone-chip" :style="{ backgroundColor: tpl.badge_colors[0] }" />
            <span class="tone-chip" :style="{ backgroundColor: tpl.badge_colors[1] }" />
          </span>
        </div>
        <p class="style-desc">{{ tpl.tagline }}</p>
        <button
          type="button"
          class="sample-btn"
          @click.stop="emit('use-example', tpl)"
        >
          Load sample
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.spec-section {
  padding: 24px 28px;
  border-bottom: 1px solid var(--rule);
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 14px;
}

.section-head h2 {
  margin: 0;
  font-size: 13px;
  font-weight: 800;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--ink);
}

.count {
  font-size: 11px;
  color: var(--ink-muted);
}

.style-matrix {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  border-top: 1px solid var(--rule-strong);
  border-left: 1px solid var(--rule-strong);
}

@media (max-width: 560px) {
  .style-matrix {
    grid-template-columns: 1fr;
  }
}

.style-cell {
  padding: 13px 14px;
  border-right: 1px solid var(--rule-strong);
  border-bottom: 1px solid var(--rule-strong);
  background: var(--paper);
  color: var(--ink);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 5px;
  transition: background-color var(--transition), color var(--transition);
}

.style-cell:hover {
  background: var(--surface-tint);
}

.style-cell.active {
  background: var(--ink);
  color: var(--paper);
}

.style-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.style-name {
  font-size: 13px;
  font-weight: 700;
  letter-spacing: -0.01em;
}

.tone-bars {
  display: inline-flex;
  gap: 2px;
  flex-shrink: 0;
}

.tone-chip {
  width: 9px;
  height: 9px;
  display: inline-block;
  border: 1px solid rgba(0, 0, 0, 0.2);
}

.style-cell.active .tone-chip {
  border-color: rgba(255, 255, 255, 0.45);
}

.style-desc {
  margin: 0;
  font-size: 12px;
  line-height: 1.35;
  color: var(--ink-secondary);
}

.style-cell.active .style-desc {
  color: #d4d3ce;
}

.sample-btn {
  align-self: flex-start;
  margin-top: 4px;
  padding: 0;
  border: none;
  background: transparent;
  font-size: 11px;
  font-weight: 600;
  text-decoration: underline;
  text-underline-offset: 3px;
  color: var(--ink);
}

.style-cell.active .sample-btn {
  color: var(--paper);
}

.sample-btn:hover {
  opacity: 0.7;
}
</style>
