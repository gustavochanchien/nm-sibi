<template>
  <span class="infotip-wrap" @keydown.escape="open = false">
    <button
      type="button"
      class="infotip-btn"
      :aria-expanded="open"
      :aria-label="`Explain ${label}`"
      @click.stop="open = !open"
      @mouseenter="open = true"
      @mouseleave="open = false"
    >
      ?
    </button>
    <span v-if="open" class="infotip-pop" role="tooltip">
      <strong>{{ label }}</strong>
      <span>{{ text }}</span>
    </span>
  </span>
</template>

<script setup>
import { ref } from 'vue';

defineProps({
  label: { type: String, required: true },
  text: { type: String, required: true },
});

const open = ref(false);
</script>
