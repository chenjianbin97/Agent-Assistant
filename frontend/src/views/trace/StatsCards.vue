<template>
  <div class="stats-row">
    <el-card class="stat-card">
      <div class="stat-value">{{ summary.total_turns }}</div>
      <div class="stat-label">总轮次</div>
    </el-card>
    <el-card class="stat-card">
      <div class="stat-value">{{ summary.total_llm_calls }}</div>
      <div class="stat-label">LLM 调用</div>
    </el-card>
    <el-card class="stat-card">
      <div class="stat-value">{{ summary.total_tool_calls }}</div>
      <div class="stat-label">工具调用</div>
    </el-card>
    <el-card class="stat-card">
      <div class="stat-value">{{ formatTokens(summary.total_tokens) }}</div>
      <div class="stat-label">Token 消耗</div>
    </el-card>
    <div class="models-row">
      <span class="models-label">模型使用：</span>
      <el-tag v-for="m in summary.models_used" :key="m" size="small">{{ m }}</el-tag>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { TraceSummary } from '@/types/agent'

defineProps<{ summary: TraceSummary }>()

function formatTokens(n: number): string {
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k'
  return String(n)
}
</script>

<style scoped>
.stats-row {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 20px;
}
.stat-card {
  flex: 1;
  min-width: 120px;
  text-align: center;
}
.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: var(--el-color-primary);
}
.stat-label {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  margin-top: 4px;
}
.models-row {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.models-label {
  color: var(--el-text-color-secondary);
}
</style>
