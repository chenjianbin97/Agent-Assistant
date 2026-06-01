<template>
  <div class="thinking-panel" v-if="hasContent">
    <div class="thinking-compact" @click="expanded = !expanded">
      <div class="thinking-left">
        <el-icon class="status-icon" :class="{ spin: isThinking }">
          <Loading v-if="isThinking" />
          <Connection v-else />
        </el-icon>
        <span class="thinking-text">{{ thinkingText }}</span>
      </div>
      <el-icon class="expand-icon" :class="{ rotated: expanded }">
        <ArrowDown />
      </el-icon>
    </div>

    <div v-if="expanded" class="thinking-details">
      <!-- Plan thought -->
      <div v-if="thinking?.planThought" class="plan-thought">
        <el-icon size="14" class="thought-icon"><MagicStick /></el-icon>
        <span class="thought-content">{{ thinking.planThought }}</span>
      </div>

      <!-- Plan steps timeline -->
      <div v-if="steps.length" class="plan-steps">
        <div
          v-for="step in steps"
          :key="step.id"
          class="step-item"
          :class="step.status"
        >
          <div class="step-dot">
            <el-icon v-if="step.status === 'done'" size="10" color="#fff"><Check /></el-icon>
            <el-icon v-else-if="step.status === 'error'" size="10" color="#fff"><Close /></el-icon>
            <div v-else-if="step.status === 'running'" class="step-pulse" />
            <div v-else class="step-idle" />
          </div>
          <div class="step-content">
            <span class="step-name">{{ step.strategy }}</span>
            <span v-if="step.toolCall" class="step-tool">调用 {{ step.toolCall.tool_name }}</span>
            <span v-if="step.toolResult?.summary" class="step-result" :class="{ error: !step.toolResult.success }">
              {{ step.toolResult.summary }}
            </span>
          </div>
        </div>
      </div>

      <!-- Raw timeline -->
      <div v-if="timeline.length" class="raw-timeline">
        <div
          v-for="item in timeline"
          :key="item.id"
          class="timeline-item"
          :class="item.type"
        >
          <template v-if="item.type === 'thinking'">
            <el-icon size="12" class="timeline-icon"><MagicStick /></el-icon>
            <span class="timeline-text">{{ item.content }}</span>
          </template>
          <template v-if="item.type === 'tool_call'">
            <el-icon size="12" class="timeline-icon tool"><Tools /></el-icon>
            <span class="timeline-text">调用 {{ item.toolName }}</span>
          </template>
          <template v-if="item.type === 'tool_result'">
            <el-icon
              size="12"
              class="timeline-icon"
              :class="item.success ? 'success' : 'error'"
            >
              <CircleCheck v-if="item.success" />
              <CircleClose v-else />
            </el-icon>
            <span class="timeline-text">{{ item.summary }}</span>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import {
  Loading, Connection, ArrowDown, MagicStick,
  Tools, CircleCheck, CircleClose, Check, Close,
} from '@element-plus/icons-vue'
import type { ThinkingProcess } from '@/types/agent'

interface Props {
  thinking?: ThinkingProcess
  isStreaming?: boolean
}

const props = defineProps<Props>()
const expanded = ref(false)

const hasContent = computed(() => {
  const t = props.thinking
  if (!t) return false
  return (
    (t.steps?.length || 0) > 0 ||
    (t.timeline?.length || 0) > 0 ||
    !!t.planThought
  )
})

const isThinking = computed(() => {
  if (!props.isStreaming) return false
  const t = props.thinking
  if (!t) return false
  return !t.isComplete
})

const thinkingText = computed(() => {
  if (!props.thinking) return ''
  const running = props.thinking.steps?.find((s: any) => s.status === 'running')
  if (running) return `正在执行: ${running.strategy || running.content || '处理中'}`
  const pending = props.thinking.steps?.find((s: any) => s.status === 'pending')
  if (pending) return `准备执行: ${pending.strategy || pending.content || '规划中'}`
  if (props.thinking.isComplete) return '思考完成'
  return '正在思考...'
})

const steps = computed(() => props.thinking?.steps || [])
const timeline = computed(() => props.thinking?.timeline || [])
</script>

<style scoped lang="scss">
.thinking-panel {
  margin-bottom: 12px;
  background: var(--color-bg-input);
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border-light);
  overflow: hidden;
}

.thinking-compact {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  cursor: pointer;
  transition: background var(--transition-fast);
  user-select: none;

  &:hover {
    background: rgba(79, 70, 229, 0.03);
  }

  .thinking-left {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .status-icon {
    color: var(--color-primary);
    flex-shrink: 0;

    &.spin {
      animation: spin 1.5s linear infinite;
    }
  }

  .thinking-text {
    font-size: 13px;
    color: var(--color-text-secondary);
  }

  .expand-icon {
    color: var(--color-text-tertiary);
    transition: transform var(--transition-fast);

    &.rotated {
      transform: rotate(180deg);
    }
  }
}

.thinking-details {
  padding: 0 14px 14px;
  border-top: 1px solid var(--color-border-light);
}

.plan-thought {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 0;
  font-size: 13px;
  color: var(--color-text-secondary);

  .thought-icon {
    color: var(--color-primary);
    margin-top: 2px;
    flex-shrink: 0;
  }
}

.plan-steps {
  position: relative;
  padding: 8px 0;

  &::before {
    content: '';
    position: absolute;
    left: 11px;
    top: 20px;
    bottom: 20px;
    width: 2px;
    background: var(--color-border);
  }

  .step-item {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding: 6px 0;
    position: relative;

    .step-dot {
      width: 20px;
      height: 20px;
      border-radius: 50%;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      margin-top: 1px;
      z-index: 1;
    }

    &.done .step-dot {
      background: var(--color-success);
    }

    &.error .step-dot {
      background: var(--color-danger);
    }

    &.running .step-dot {
      background: var(--color-primary);
    }

    &.pending .step-dot {
      background: var(--color-bg-input);
      border: 2px solid var(--color-border);
    }

    .step-pulse {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: #fff;
      animation: pulse 1.5s ease-in-out infinite;
    }

    .step-idle {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--color-border);
    }

    .step-content {
      display: flex;
      flex-direction: column;
      gap: 2px;
      flex: 1;
      min-width: 0;

      .step-name {
        font-size: 13px;
        color: var(--color-text-primary);
      }

      .step-tool {
        font-size: 12px;
        color: var(--color-primary);
      }

      .step-result {
        font-size: 12px;
        color: var(--color-text-secondary);

        &.error {
          color: var(--color-danger);
        }
      }
    }
  }
}

.raw-timeline {
  padding: 8px 0;
  display: flex;
  flex-direction: column;
  gap: 6px;

  .timeline-item {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;

    .timeline-icon {
      flex-shrink: 0;
      color: var(--color-text-tertiary);

      &.tool {
        color: var(--color-primary);
      }

      &.success {
        color: var(--color-success);
      }

      &.error {
        color: var(--color-danger);
      }
    }

    .timeline-text {
      color: var(--color-text-secondary);
    }
  }
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.6; transform: scale(0.8); }
}
</style>
