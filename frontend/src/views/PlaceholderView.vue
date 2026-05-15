<script setup>
import { NEmpty } from 'naive-ui'

defineProps({
  title: {
    type: String,
    required: true,
  },
})
</script>

<template>
  <n-empty :description="`${title} — скоро`" />
</template>
