<template>
  <div class="trace-view">
    <!-- Header -->
    <div class="trace-header">
      <el-button text @click="$router.back()">← 返回</el-button>
      <h2>{{ data?.title || '会话追踪' }}</h2>
      <el-button :icon="Refresh" @click="load" :loading="loading" circle size="small" />
    </div>

    <!-- Loading -->
    <el-skeleton v-if="loading" :rows="8" animated />

    <!-- Error -->
    <el-result v-else-if="error" status="error" :sub-description="error">
      <template #extra>
        <el-button @click="load">重试</el-button>
      </template>
    </el-result>

    <!-- Empty -->
    <el-empty v-else-if="!data || data.turns.length === 0" description="该会话暂无交互记录" />

    <!-- Data -->
    <template v-else>
      <StatsCards :summary="data.summary" />
      <TurnList :turns="data.turns" />
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { Refresh } from '@element-plus/icons-vue'
import { getConversationTurns } from '@/api/trace'
import type { TraceResponse } from '@/types/agent'
import StatsCards from './StatsCards.vue'
import TurnList from './TurnList.vue'

const route = useRoute()
const conversationId = route.params.id as string

const data = ref<TraceResponse | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)

async function load() {
  loading.value = true
  error.value = null
  try {
    data.value = await getConversationTurns(conversationId)
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.trace-view {
  max-width: 960px;
  width: 100%;
  margin: 0 auto;
  padding: 24px;
  height: 100%;
  overflow-y: auto;
  box-sizing: border-box;
}
.trace-header {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 24px;
}
.trace-header h2 {
  flex: 1;
  font-size: 20px;
  margin: 0;
}
</style>
