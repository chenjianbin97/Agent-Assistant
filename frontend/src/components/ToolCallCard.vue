<template>
  <div class="tool-call-card" :class="{ expanded: isExpanded }">
    <div class="tool-header" @click="isExpanded = !isExpanded">
      <el-icon class="tool-icon" :class="{ spin: status === 'running' }">
        <Loading v-if="status === 'running'" />
        <CircleCheck v-else-if="status === 'done'" class="success" />
        <CircleClose v-else-if="status === 'error'" class="error" />
        <Connection v-else />
      </el-icon>
      <span class="tool-name">{{ toolName }}</span>
      <span v-if="summary" class="tool-summary">{{ summary }}</span>
      <el-icon class="expand-arrow"><ArrowDown v-if="isExpanded" /><ArrowRight v-else /></el-icon>
    </div>
    <div v-if="isExpanded" class="tool-body">
      <div v-if="arguments" class="tool-section">
        <div class="section-label">参数</div>
        <pre class="code-block">{{ JSON.stringify(arguments, null, 2) }}</pre>
      </div>
      <div v-if="result" class="tool-section">
        <div class="section-label">结果</div>
        <pre class="code-block">{{ formatResult(result) }}</pre>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import {
  Connection, CircleCheck, CircleClose, Loading,
  ArrowDown, ArrowRight,
} from '@element-plus/icons-vue'

interface Props {
  toolName: string
  status: 'pending' | 'running' | 'done' | 'error'
  arguments?: Record<string, any>
  summary?: string
  result?: any
}

defineProps<Props>()

const isExpanded = ref(false)

function formatResult(result: any): string {
  if (typeof result === 'string') return result
  try {
    return JSON.stringify(result, null, 2)
  } catch {
    return String(result)
  }
}
</script>

<style scoped lang="scss">
.tool-call-card {
  background: #f5f5f5;
  border-radius: 8px;
  border: 1px solid #e8e8e8;
  overflow: hidden;
  margin-bottom: 4px;

  .tool-header {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 10px;
    cursor: pointer;
    user-select: none;
    transition: background 0.2s;

    &:hover {
      background: #eee;
    }

    .tool-icon {
      font-size: 14px;

      &.spin {
        animation: spin 1s linear infinite;
      }

      .success {
        color: #10b981;
      }

      .error {
        color: #ef4444;
      }
    }

    .tool-name {
      font-size: 12px;
      font-weight: 600;
      color: #444;
      font-family: 'Monaco', 'Menlo', monospace;
    }

    .tool-summary {
      flex: 1;
      font-size: 11px;
      color: #888;
      text-align: right;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      margin-right: 4px;
    }

    .expand-arrow {
      font-size: 11px;
      color: #aaa;
    }
  }

  .tool-body {
    padding: 0 10px 10px;
    border-top: 1px solid #eee;

    .tool-section {
      margin-top: 8px;

      .section-label {
        font-size: 10px;
        font-weight: 600;
        color: #999;
        text-transform: uppercase;
        margin-bottom: 4px;
        letter-spacing: 0.5px;
      }

      .code-block {
        margin: 0;
        padding: 8px 10px;
        background: #1e1e1e;
        color: #d4d4d4;
        border-radius: 6px;
        font-size: 11px;
        font-family: 'Monaco', 'Menlo', monospace;
        overflow-x: auto;
        max-height: 180px;
        overflow-y: auto;
      }
    }
  }
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
