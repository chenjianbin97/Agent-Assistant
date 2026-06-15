<template>
  <aside
    class="right-panel"
    :class="{ expanded: isExpanded || traceStore.panelExpanded }"
    @mouseenter="isExpanded = true"
    @mouseleave="isExpanded = false"
  >
    <!-- Collapsed state -->
    <div v-if="!isExpanded && !traceStore.panelExpanded" class="collapsed-label">
      <span class="collapsed-text">调</span>
      <span class="collapsed-text">试</span>
      <span v-if="traceStore.hasActiveTurn" class="streaming-dot" />
    </div>

    <!-- Expanded state -->
    <template v-else>
      <div class="panel-header">
        <div class="panel-title">
          <span class="title-icon">📊</span>
          <span>会话追踪</span>
        </div>
        <div class="panel-actions">
          <span v-if="traceStore.hasActiveTurn" class="streaming-indicator">
            <span class="pulse-dot" /> 进行中
          </span>
          <button
            class="icon-btn"
            :class="{ spinning: traceStore.loading }"
            title="刷新"
            @click="handleRefresh"
          >
            ↻
          </button>
        </div>
      </div>

      <div class="panel-body">
        <!-- Loading -->
        <div v-if="traceStore.loading && traceStore.turns.length === 0" class="panel-state">
          <div class="loading-spinner" />
          <span>加载中...</span>
        </div>

        <!-- Error -->
        <div v-else-if="traceStore.error" class="panel-state">
          <span class="state-icon">⚠️</span>
          <span>{{ traceStore.error }}</span>
          <button class="retry-btn" @click="handleRefresh">重试</button>
        </div>

        <!-- Empty -->
        <div
          v-else-if="!traceStore.summary || traceStore.turns.length === 0"
          class="panel-state"
        >
          <span class="state-icon">📭</span>
          <span>暂无交互记录</span>
          <span class="state-hint">发送消息后自动记录</span>
        </div>

        <!-- Data -->
        <template v-else>
          <StatsCards :summary="traceStore.summary" />
          <TurnList :turns="traceStore.turns" />
        </template>
      </div>
    </template>
  </aside>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useTraceStore } from '@/stores/trace'
import StatsCards from '@/views/trace/StatsCards.vue'
import TurnList from '@/views/trace/TurnList.vue'

const traceStore = useTraceStore()
const isExpanded = ref(false)

function handleRefresh() {
  if (traceStore.conversationId) {
    traceStore.fetchTurns(traceStore.conversationId)
  }
}
</script>

<style scoped lang="scss">
.right-panel {
  width: 48px;
  height: 100vh;
  background: #f8fafc;
  display: flex;
  flex-direction: column;
  position: relative;
  flex-shrink: 0;
  transition: width var(--transition-normal);
  overflow: hidden;
  border-left: 1px solid #e2e8f0;

  &.expanded {
    width: 360px;
  }

  .collapsed-label {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 4px;
    position: relative;

    .collapsed-text {
      font-size: 13px;
      color: #94a3b8;
      writing-mode: vertical-rl;
      letter-spacing: 2px;
    }

    .streaming-dot {
      position: absolute;
      top: 12px;
      right: 12px;
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: #10b981;
      box-shadow: 0 0 6px rgba(16, 185, 129, 0.5);
      animation: pulse 1.5s ease-in-out infinite;
    }
  }

  .panel-header {
    height: 48px;
    display: flex;
    align-items: center;
    padding: 0 14px;
    gap: 8px;
    flex-shrink: 0;
    background: #fff;
    border-bottom: 1px solid #e2e8f0;

    .panel-title {
      display: flex;
      align-items: center;
      gap: 6px;
      color: #0f172a;
      font-size: 14px;
      font-weight: 600;
      flex: 1;
      white-space: nowrap;

      .title-icon {
        font-size: 14px;
      }
    }

    .panel-actions {
      display: flex;
      align-items: center;
      gap: 8px;

      .streaming-indicator {
        display: flex;
        align-items: center;
        gap: 4px;
        font-size: 10px;
        color: #10b981;
        white-space: nowrap;

        .pulse-dot {
          width: 6px;
          height: 6px;
          border-radius: 50%;
          background: #10b981;
          animation: pulse 1.5s ease-in-out infinite;
        }
      }

      .icon-btn {
        width: 28px;
        height: 28px;
        border-radius: 6px;
        border: 1px solid #e2e8f0;
        background: #fff;
        color: #94a3b8;
        cursor: pointer;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 16px;
        transition: all 0.15s ease;

        &:hover {
          background: #f1f5f9;
          color: #475569;
        }

        &.spinning {
          animation: spin 1s linear infinite;
        }
      }
    }
  }

  .panel-body {
    flex: 1;
    overflow-y: auto;
    padding: 12px 14px;
    min-height: 0;

    &::-webkit-scrollbar {
      width: 4px;
    }

    &::-webkit-scrollbar-track {
      background: transparent;
    }

    &::-webkit-scrollbar-thumb {
      background: #e2e8f0;
      border-radius: 2px;
    }
  }

  .panel-state {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 40px 16px;
    color: #94a3b8;
    font-size: 13px;
    text-align: center;

    .state-icon {
      font-size: 24px;
    }

    .state-hint {
      font-size: 11px;
      color: #cbd5e1;
    }

    .retry-btn {
      margin-top: 4px;
      padding: 4px 14px;
      border-radius: 6px;
      border: 1px solid #e2e8f0;
      background: #fff;
      color: #475569;
      font-size: 12px;
      cursor: pointer;

      &:hover {
        background: #f1f5f9;
      }
    }
  }

  .loading-spinner {
    width: 20px;
    height: 20px;
    border: 2px solid #e2e8f0;
    border-top-color: #4f46e5;
    border-radius: 50%;
    animation: spin 0.8s linear infinite;
  }
}

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.5; transform: scale(1.3); }
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
