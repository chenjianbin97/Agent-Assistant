<template>
  <div class="interaction-item" :class="interaction.type">
    <!-- Assistant interaction -->
    <template v-if="interaction.type === 'assistant'">
      <div class="ii-header">
        <el-tag size="small" type="primary">Round {{ (interaction as AssistantInteraction).round }}</el-tag>
        <span class="ii-model">{{ (interaction as AssistantInteraction).model }}</span>
        <span class="ii-meta">{{ formatTokens((interaction as AssistantInteraction).usage.total_tokens || 0) }}tk</span>
        <span class="ii-meta">{{ formatMs((interaction as AssistantInteraction).duration_ms) }}</span>
      </div>

      <div v-if="(interaction as AssistantInteraction).reasoning" class="ii-reasoning">
        <el-text size="small" type="info">💭 思考：{{ (interaction as AssistantInteraction).reasoning }}</el-text>
      </div>

      <div v-if="(interaction as AssistantInteraction).tool_calls?.length" class="ii-tools">
        <div v-for="tc in (interaction as AssistantInteraction).tool_calls" :key="tc.id" class="ii-tool-call">
          <el-text tag="strong" size="small">🔧 {{ tc.name }}</el-text>
          <el-input
            :model-value="JSON.stringify(tc.arguments, null, 2)"
            type="textarea"
            :rows="2"
            readonly
            size="small"
          />
        </div>
      </div>

      <div v-if="(interaction as AssistantInteraction).content" class="ii-content">
        <el-text size="small">{{ (interaction as AssistantInteraction).content }}</el-text>
      </div>
    </template>

    <!-- Tool result interaction -->
    <template v-if="interaction.type === 'tool_result'">
      <div class="ii-header">
        <el-tag size="small" :type="(interaction as ToolResultInteraction).is_error ? 'danger' : 'success'">
          结果
        </el-tag>
        <span class="ii-model">{{ (interaction as ToolResultInteraction).tool_name }}</span>
        <span class="ii-summary">{{ (interaction as ToolResultInteraction).summary }}</span>
      </div>
      <el-collapse-transition>
        <div v-if="expanded" class="ii-tool-content">
          <el-input
            :model-value="(interaction as ToolResultInteraction).content"
            type="textarea"
            :rows="5"
            readonly
            size="small"
          />
          <el-text v-if="(interaction as ToolResultInteraction).content_truncated" size="small" type="warning">
            内容已截断（超过2000字符）
          </el-text>
        </div>
      </el-collapse-transition>
      <el-button
        v-if="(interaction as ToolResultInteraction).content && (interaction as ToolResultInteraction).content.length > 80"
        text
        size="small"
        @click="expanded = !expanded"
      >
        {{ expanded ? '收起详情' : '展开详情' }}
      </el-button>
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

function formatMs(ms: number): string {
  if (ms >= 1000) return (ms / 1000).toFixed(1) + 's'
  return ms + 'ms'
}
</script>

<style scoped>
.interaction-item {
  padding: 12px 16px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}
.interaction-item:last-child { border-bottom: none; }
.ii-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
}
.ii-model { font-size: 13px; color: var(--el-text-color-secondary); }
.ii-meta { font-size: 12px; color: var(--el-text-color-placeholder); }
.ii-summary { font-size: 13px; }
.ii-reasoning { margin: 6px 0; }
.ii-tools { margin: 6px 0; }
.ii-tool-call { margin: 4px 0; }
.ii-content { margin-top: 6px; }
.ii-tool-content { margin: 8px 0; }
</style>
