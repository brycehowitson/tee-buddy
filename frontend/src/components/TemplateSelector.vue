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
  <section class="panel">
    <div class="panel-title">
      <span>1. Choose a Design Template</span>
      <span class="hint">{{ templates.length }} styles</span>
    </div>

    <div class="template-grid">
      <button
        v-for="tpl in templates"
        :key="tpl.id"
        type="button"
        class="tpl-card"
        :class="{ active: tpl.id === selectedId }"
        @click="emit('select', tpl.id)"
      >
        <div
          class="swatch"
          :style="{
            background: `linear-gradient(135deg, ${tpl.badge_colors[0]}, ${tpl.badge_colors[1]})`,
          }"
        />
        <div class="tpl-body">
          <div class="tpl-name">{{ tpl.name }}</div>
          <div class="tpl-tagline">{{ tpl.tagline }}</div>
          <span
            class="example-link"
            role="button"
            tabindex="0"
            @click.stop="emit('use-example', tpl)"
            @keydown.enter.stop="emit('use-example', tpl)"
          >
            Load example prompt →
          </span>
        </div>
      </button>
    </div>
  </section>
</template>

<style scoped>
.hint {
  font-size: 12px;
  color: var(--muted);
  font-weight: 400;
}

.template-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

@media (max-width: 600px) {
  .template-grid {
    grid-template-columns: 1fr;
  }
}

.tpl-card {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 12px;
  border-radius: 10px;
  border: 1px solid var(--border);
  background: var(--surface-2);
  color: var(--text);
  text-align: left;
  transition: border-color 0.15s ease, transform 0.12s ease;
}

.tpl-card:hover {
  border-color: #4f46e5;
}

.tpl-card.active {
  border-color: var(--accent);
  box-shadow: 0 0 0 1px var(--accent);
  background: #23283a;
}

.swatch {
  width: 34px;
  height: 34px;
  border-radius: 8px;
  flex-shrink: 0;
  margin-top: 2px;
}

.tpl-body {
  min-width: 0;
}

.tpl-name {
  font-size: 13px;
  font-weight: 600;
}

.tpl-tagline {
  font-size: 12px;
  color: var(--muted);
  margin-top: 2px;
  line-height: 1.35;
}

.example-link {
  display: inline-block;
  margin-top: 6px;
  font-size: 11px;
  color: #a5b4fc;
}

.example-link:hover {
  text-decoration: underline;
}
</style>
