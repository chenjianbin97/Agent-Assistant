<template>
  <el-collapse v-model="activeTurns">
    <TurnPanel v-for="turn in turns" :key="turn.turn_id" :turn="turn" />
  </el-collapse>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { Turn } from '@/types/agent'
import TurnPanel from './TurnPanel.vue'

defineProps<{ turns: Turn[] }>()
const activeTurns = ref<string[]>([])
</script>
