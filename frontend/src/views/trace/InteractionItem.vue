<template>
  <div class="interaction-item" :class="interaction.type">
    <!-- Assistant interaction -->
    <template v-if="interaction.type === 'assistant'">
      <div class="ix-row">
        <span class="ix-icon">🤖</span>
        <div class="ix-body">
          <div class="ix-meta">
            <span class="ix-model">{{ (interaction as AssistantInteraction).model || 'unknown' }}</span>
            <span class="ix-tokens">{{ formatTokens((interaction as AssistantInteraction).usage?.total_tokens || 0) }} tokens</span>
          </div>
          <div v-if="(interaction as AssistantInteraction).reasoning" class="ix-reasoning">
            <div class="ix-row sub">
              <span class="ix-icon">💭</span>
              <div class="ix-body">
                <div class="ix-label">思考</div>
                <div class="ix-text reasoning-text">{{ (interaction as AssistantInteraction).reasoning }}</div>
              </div>
            </div>
          </div>
          <div v-if="(interaction as AssistantInteraction).tool_calls?.length" class="ix-tools">
            <div v-for="tc in (interaction as AssistantInteraction).tool_calls" :key="tc.id" class="ix-row sub">
              <span class="ix-icon">🔧</span>
              <div class="ix-body">
                <div class="ix-label">{{ tc.name }}</div>
                <div class="ix-code">{{ JSON.stringify(tc.arguments, null, 2) }}</div>
              </div>
            </div>
          </div>
          <div v-if="(interaction as AssistantInteraction).content" class="ix-content">
            {{ (interaction as AssistantInteraction).content }}
          </div>
        </div>
      </div>
    </template>

    <!-- Tool result interaction -->
    <template v-if="interaction.type === 'tool_result'">
      <div class="ix-row">
        <span class="ix-icon">{{ (interaction as ToolResultInteraction).is_error ? '❌' : '📋' }}</span>
        <div class="ix-body">
          <div class="ix-meta">
            <span class="ix-model">{{ (interaction as ToolResultInteraction).tool_name }}</span>
            <span class="ix-tokens">{{ (interaction as ToolResultInteraction).summary }}</span>
          </div>
          <div v-if="expanded" class="ix-code full">
            {{ (interaction as ToolResultInteraction).content }}
          </div>
          <button
            v-if="(interaction as ToolResultInteraction).content?.length > 80"
            class="ix-expand-btn"
            @click="expanded = !expanded"
          >
            {{ expanded ? '收起' : '展开详情' }}
          </button>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { Interaction, AssistantInteraction, ToolResultInteraction } from '@/types/agent'

defineProps<{ interaction: Interaction }>()
const expanded = ref(false)

function formatTokens(n: number): string {
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k'
  return String(n)
}
</script>

<style scoped>
.interaction-item {
  padding: 4px 0;
}

.ix-row {
  display: flex;
  gap: 6px;
  align-items: flex-start;
}

.ix-row.sub {
  margin-top: 4px;
}

.ix-icon {
  font-size: 14px;
  flex-shrink: 0;
  width: 20px;
  text-align: center;
}

.ix-body {
  flex: 1;
  min-width: 0;
}

.ix-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 2px;
}

.ix-model {
  font-size: 10px;
  color: #94a3b8;
  font-weight: 500;
}

.ix-tokens {
  font-size: 10px;
  color: #cbd5e1;
}

.ix-label {
  font-size: 10px;
  color: #94a3b8;
  margin-bottom: 2px;
}

.ix-reasoning {
  margin-top: 2px;
}

.reasoning-text {
  color: #78716c !important;
  font-style: italic;
}

.ix-text {
  font-size: 11px;
  color: #475569;
  line-height: 1.5;
}

.ix-content {
  margin-top: 4px;
  font-size: 12px;
  color: #334155;
  line-height: 1.6;
}

.ix-tools {
  margin-top: 2px;
}

.ix-code {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  padding: 6px 10px;
  font-size: 11px;
  color: #64748b;
  font-family: 'Monaco', 'Menlo', 'Consolas', monospace;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 80px;
  overflow-y: auto;
  line-height: 1.4;
}

.ix-code.full {
  max-height: 200px;
  margin-top: 4px;
}

.ix-expand-btn {
  background: none;
  border: none;
  color: #94a3b8;
  font-size: 11px;
  cursor: pointer;
  padding: 2px 0;
  margin-top: 2px;
}

.ix-expand-btn:hover {
  color: #4f46e5;
}
</style>
