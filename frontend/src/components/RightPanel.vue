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
        <span class="panel-title">会话追踪</span>
        <div class="panel-actions">
          <span v-if="traceStore.hasActiveTurn" class="streaming-indicator">
            <span class="pulse-dot" /> 进行中
          </span>
          <el-button
            :icon="Refresh"
            :loading="traceStore.loading"
            circle
            size="small"
            @click="handleRefresh"
          />
        </div>
      </div>

      <div class="panel-body">
        <!-- Loading -->
        <el-skeleton v-if="traceStore.loading && traceStore.turns.length === 0" :rows="6" animated />

        <!-- Error -->
        <el-result
          v-else-if="traceStore.error"
          status="error"
          sub-description="加载失败"
        >
          <template #extra>
            <el-button size="small" @click="handleRefresh">重试</el-button>
          </template>
        </el-result>

        <!-- Empty -->
        <el-empty
          v-else-if="!traceStore.summary || traceStore.turns.length === 0"
          description="暂无交互记录"
          :image-size="60"
        />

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
import { Refresh } from '@element-plus/icons-vue'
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
  background: var(--color-bg-sidebar);
  display: flex;
  flex-direction: column;
  position: relative;
  flex-shrink: 0;
  transition: width var(--transition-normal);
  overflow: hidden;
  border-left: 1px solid rgba(255, 255, 255, 0.06);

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
      color: #64748b;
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
    height: 56px;
    display: flex;
    align-items: center;
    padding: 0 16px;
    gap: 8px;
    flex-shrink: 0;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);

    .panel-title {
      color: #e2e8f0;
      font-size: 15px;
      font-weight: 600;
      flex: 1;
      white-space: nowrap;
    }

    .panel-actions {
      display: flex;
      align-items: center;
      gap: 8px;

      .streaming-indicator {
        display: flex;
        align-items: center;
        gap: 4px;
        font-size: 11px;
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
    }
  }

  .panel-body {
    flex: 1;
    overflow-y: auto;
    padding: 12px;
    min-height: 0;
    color: #94a3b8;
    font-size: 13px;

    &::-webkit-scrollbar {
      width: 4px;
    }

    &::-webkit-scrollbar-track {
      background: transparent;
    }

    &::-webkit-scrollbar-thumb {
      background: rgba(255, 255, 255, 0.08);
      border-radius: 2px;
    }
  }
}

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.5; transform: scale(1.3); }
}
</style>
