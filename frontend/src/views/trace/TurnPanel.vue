<template>
  <div class="turn-card" :class="{ expanded }">
    <!-- Header -->
    <div class="turn-header" @click="expanded = !expanded">
      <span class="turn-badge" :class="badgeClass">T{{ turn.turn_id }}</span>
      <span class="turn-preview">{{ turn.user_message.slice(0, 40) }}{{ turn.user_message.length > 40 ? '...' : '' }}</span>
      <span class="turn-stats">
        <span>{{ turn.stats.llm_calls }} LLM</span>
        <span v-if="turn.stats.tool_calls" class="has-tools">{{ turn.stats.tool_calls }} tool</span>
      </span>
      <span class="turn-arrow">▸</span>
    </div>

    <!-- Expanded body -->
    <div v-if="expanded" class="turn-body">
      <!-- User message -->
      <div class="timeline">
        <div class="tl-item">
          <span class="tl-dot user"></span>
          <div class="tl-content">
            <div class="tl-label">用户</div>
            <div class="tl-text">{{ turn.user_message }}</div>
          </div>
        </div>

        <!-- Interactions with connecting line -->
        <div class="tl-connector">
          <div class="tl-line"></div>
          <div class="tl-items">
            <InteractionItem
              v-for="(ix, idx) in turn.interactions"
              :key="idx"
              :interaction="ix"
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import type { Turn } from '@/types/agent'
import InteractionItem from './InteractionItem.vue'

const props = defineProps<{ turn: Turn }>()
const expanded = ref(false)

const badgeClass = computed(() => {
  if (props.turn.stats.tool_calls > 0) return 'multi'
  return 'simple'
})
</script>

<style scoped>
.turn-card {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  margin-bottom: 8px;
  overflow: hidden;
  transition: box-shadow 0.15s ease;
}

.turn-card:hover {
  border-color: #cbd5e1;
}

.turn-card.expanded {
  box-shadow: 0 1px 3px rgba(0,0,0,0.04);
}

.turn-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  cursor: pointer;
  user-select: none;
}

.turn-header:hover {
  background: #fafafa;
}

.turn-badge {
  font-size: 10px;
  font-weight: 600;
  padding: 2px 6px;
  border-radius: 4px;
  flex-shrink: 0;
}

.turn-badge.simple {
  background: #eef2ff;
  color: #4f46e5;
}

.turn-badge.multi {
  background: #fef3c7;
  color: #92400e;
}

.turn-preview {
  flex: 1;
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}

.turn-stats {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 10px;
  color: #94a3b8;
  flex-shrink: 0;
}

.turn-stats .has-tools {
  color: #16a34a;
}

.turn-arrow {
  font-size: 10px;
  color: #cbd5e1;
  flex-shrink: 0;
  transition: transform 0.15s ease;
}

.turn-card.expanded .turn-arrow {
  transform: rotate(90deg);
}

.turn-body {
  padding: 0 14px 14px;
}

/* Timeline */
.timeline {
  position: relative;
}

.tl-item {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 4px 0;
}

.tl-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
  margin-top: 4px;
}

.tl-dot.user {
  background: #94a3b8;
}

.tl-label {
  font-size: 10px;
  color: #94a3b8;
  margin-bottom: 1px;
}

.tl-text {
  font-size: 12px;
  color: #475569;
  line-height: 1.5;
}

.tl-connector {
  display: flex;
  gap: 10px;
}

.tl-line {
  width: 2px;
  background: #e2e8f0;
  flex-shrink: 0;
  margin-left: 3px;
  border-radius: 1px;
}

.tl-items {
  flex: 1;
  min-width: 0;
  padding: 4px 0;
}
</style>
