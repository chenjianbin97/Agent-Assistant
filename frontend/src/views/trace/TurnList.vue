<template>
  <div class="turn-list">
    <TurnPanel v-for="turn in turns" :key="turn.turn_id" :turn="turn" />
  </div>
</template>

<script setup lang="ts">
import type { Turn } from '@/types/agent'
import TurnPanel from './TurnPanel.vue'

defineProps<{ turns: Turn[] }>()
</script>
