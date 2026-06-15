<template>
  <div class="stats-section">
    <div class="stats-row">
      <div class="stat-card">
        <div class="stat-value turns">{{ summary.total_turns }}</div>
        <div class="stat-label">Turns</div>
      </div>
      <div class="stat-card">
        <div class="stat-value llm">{{ summary.total_llm_calls }}</div>
        <div class="stat-label">LLM</div>
      </div>
      <div class="stat-card">
        <div class="stat-value tools">{{ summary.total_tool_calls }}</div>
        <div class="stat-label">Tools</div>
      </div>
      <div class="stat-card">
        <div class="stat-value tokens">{{ formatTokens(summary.total_tokens) }}</div>
        <div class="stat-label">Tokens</div>
      </div>
    </div>
    <div v-if="summary.models_used.length" class="models-row">
      <span class="models-label">模型：</span>
      <span v-for="m in summary.models_used" :key="m" class="model-tag">{{ m }}</span>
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
.stats-section {
  margin-bottom: 14px;
}

.stats-row {
  display: flex;
  gap: 6px;
}

.stat-card {
  flex: 1;
  min-width: 0;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 8px 6px;
  text-align: center;
}

.stat-value {
  font-size: 18px;
  font-weight: 700;
  line-height: 1.2;
}

.stat-value.turns { color: #0f172a; }
.stat-value.llm { color: #4f46e5; }
.stat-value.tools { color: #16a34a; }
.stat-value.tokens { color: #b45309; font-size: 15px; }

.stat-label {
  font-size: 10px;
  color: #94a3b8;
  margin-top: 2px;
}

.models-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 8px;
  flex-wrap: wrap;
}

.models-label {
  font-size: 11px;
  color: #64748b;
}

.model-tag {
  background: #eef2ff;
  color: #4f46e5;
  padding: 1px 8px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
}
</style>
