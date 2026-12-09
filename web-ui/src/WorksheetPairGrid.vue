<script setup lang="ts">
defineProps<{ title: string; leftLabel: string; rightLabel: string; hasRows: boolean }>()
</script>

<template>
  <fieldset class="worksheet-pair-grid">
    <legend>{{ title }}</legend>
    <div v-if="hasRows" aria-hidden="true" class="worksheet-pair-heading">
      <span>{{ leftLabel }}</span><span>{{ rightLabel }}</span>
    </div>
    <slot />
  </fieldset>
</template>

<style scoped>
.worksheet-pair-grid { grid-template-columns: minmax(0, 1fr); }
.worksheet-pair-heading, .worksheet-pair-grid :deep(.worksheet-pair-row) {
  display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 4.5em;
  align-items: center; gap: var(--ui-field-gap);
}
.worksheet-pair-heading { color: var(--ui-text-secondary); }
.worksheet-pair-grid :deep(.worksheet-pair-row select) { width: 100%; min-width: 0; }
.worksheet-pair-grid :deep(> button) { justify-self: start; }
.worksheet-pair-grid :deep(p) { margin: 0; }
</style>
