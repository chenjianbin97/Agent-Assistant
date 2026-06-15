import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { Turn, TraceSummary } from '@/types/agent'
import { getConversationTurns } from '@/api/trace'

export const useTraceStore = defineStore('trace', () => {
  const conversationId = ref<string | null>(null)
  const turns = ref<Turn[]>([])
  const summary = ref<TraceSummary | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const isStreaming = ref(false)
  const panelExpanded = ref(false)

  const hasActiveTurn = computed(() => isStreaming.value)

  async function fetchTurns(convId: string) {
    conversationId.value = convId
    loading.value = true
    error.value = null
    try {
      const data = await getConversationTurns(convId)
      turns.value = data.turns
      summary.value = data.summary
    } catch (e: any) {
      error.value = e?.response?.data?.detail || e?.message || '加载失败'
      turns.value = []
      summary.value = null
    } finally {
      loading.value = false
    }
  }

  function startStreaming(convId?: string) {
    isStreaming.value = true
    if (convId) {
      conversationId.value = convId
    }
  }

  function finishStreaming() {
    isStreaming.value = false
    if (conversationId.value) {
      fetchTurns(conversationId.value)
    }
  }

  function openPanel(convId: string) {
    panelExpanded.value = true
    fetchTurns(convId)
  }

  function closePanel() {
    panelExpanded.value = false
  }

  function reset() {
    conversationId.value = null
    turns.value = []
    summary.value = null
    loading.value = false
    error.value = null
    isStreaming.value = false
  }

  return {
    conversationId,
    turns,
    summary,
    loading,
    error,
    isStreaming,
    panelExpanded,
    hasActiveTurn,
    fetchTurns,
    startStreaming,
    finishStreaming,
    openPanel,
    closePanel,
    reset,
  }
})
