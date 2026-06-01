<template>
  <el-collapse-item :name="turn.turn_id">
    <template #title>
      <div class="turn-title">
        <strong>Turn {{ turn.turn_id }}</strong>
        <span class="turn-preview">{{ turn.user_message.slice(0, 60) }}{{ turn.user_message.length > 60 ? '...' : '' }}</span>
        <span class="turn-stats">
          {{ turn.stats.llm_calls }} LLM · {{ turn.stats.tool_calls }} 工具 · {{ formatMs(turn.stats.duration_ms) }}
        </span>
      </div>
    </template>
    <div class="turn-user-msg">
      <el-text tag="div" size="small" type="info">💬 {{ turn.user_message }}</el-text>
    </div>
    <InteractionItem
      v-for="(ix, idx) in turn.interactions"
      :key="idx"
      :interaction="ix"
    />
  </el-collapse-item>
</template>

<script setup lang="ts">
import type { Turn } from '@/types/agent'
import InteractionItem from './InteractionItem.vue'

defineProps<{ turn: Turn }>()

function formatMs(ms: number): string {
  if (ms >= 1000) return (ms / 1000).toFixed(1) + 's'
  return ms + 'ms'
}
</script>

<style scoped>
.turn-title {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
}
.turn-preview {
  color: var(--el-text-color-secondary);
  font-weight: normal;
  font-size: 13px;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.turn-stats {
  font-size: 12px;
  color: var(--el-text-color-placeholder);
  font-weight: normal;
  white-space: nowrap;
}
.turn-user-msg {
  padding: 8px 16px;
  background: var(--el-fill-color-light);
  border-radius: 6px;
  margin: 0 16px 12px;
}
</style>
