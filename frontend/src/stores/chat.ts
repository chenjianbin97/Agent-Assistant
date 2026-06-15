import { defineStore } from 'pinia'
import { ref } from 'vue'
import axios from 'axios'
import type { ThinkingProcess, AgentStreamEvent } from '@/types/agent'
import { useTraceStore } from '@/stores/trace'

const API_URL = '/api/v1'

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  references?: any[]
  images?: Array<{ url?: string; media_type?: string }>  // 新增
  created_at: string
  thinking?: ThinkingProcess
  isStreaming?: boolean
}

interface Conversation {
  id: string
  title: string
  message_count: number
  last_message_at: string
}

function getAuthToken(): string | null {
  return localStorage.getItem('token')
}

async function parseSSEStream(
  reader: ReadableStreamDefaultReader<Uint8Array>,
  onEvent: (event: AgentStreamEvent) => void,
): Promise<void> {
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i].trim()
      if (line.startsWith('data: ')) {
        const data = line.slice(6)
        if (data === '[DONE]') continue
        try {
          const event = JSON.parse(data) as AgentStreamEvent
          onEvent(event)
        } catch {
          // ignore malformed lines
        }
      }
    }
  }
}

export const useChatStore = defineStore('chat', () => {
  const conversations = ref<Conversation[]>([])
  const currentConversation = ref<Conversation | null>(null)
  const messages = ref<Message[]>([])
  const loading = ref(false)
  const traceStore = useTraceStore()

  const fetchConversations = async () => {
    const response = await axios.get(`${API_URL}/conversations`)
    conversations.value = response.data
  }

  const createConversation = () => {
    messages.value = []
    currentConversation.value = null
  }

  const selectConversation = async (conversation: Conversation) => {
    messages.value = []
    currentConversation.value = conversation
    try {
      await fetchMessages(conversation.id)
    } catch (error: any) {
      console.error('Failed to fetch messages:', error)
      if (error.response?.status === 401) {
        currentConversation.value = null
        messages.value = []
      }
    }
  }

  const fetchMessages = async (conversationId: string) => {
    const response = await axios.get(`${API_URL}/conversations/${conversationId}`)
    messages.value = (response.data.messages || []).map((m: any) => ({
      ...m,
      thinking: m.role === 'assistant' ? { steps: [], timeline: [], isComplete: true } : undefined,
    }))
  }

  const sendMessage = async (content: string, docIds?: string[], imageId?: string, imageUrl?: string) => {
    // Create conversation in DB only when first message is sent
    if (!currentConversation.value) {
      try {
        const response = await axios.post(`${API_URL}/conversations`, {
          title: '新对话',
        })
        currentConversation.value = response.data
        conversations.value.unshift(response.data)
      } catch (error: any) {
        console.error('Create conversation failed:', error)
        loading.value = false
        return
      }
    }

    loading.value = true
    traceStore.startStreaming(currentConversation.value?.id)

    // Add user message locally
    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: content || (imageId ? '[图片]' : '[文件]'),
      images: imageUrl ? [{ url: imageUrl }] : undefined,
      created_at: new Date().toISOString(),
    }
    messages.value.push(userMessage)

    // Add assistant placeholder
    const assistantMessage: Message = {
      id: (Date.now() + 1).toString(),
      role: 'assistant',
      content: '',
      thinking: { steps: [], timeline: [], isComplete: false },
      isStreaming: true,
      created_at: new Date().toISOString(),
    }
    messages.value.push(assistantMessage)

    // 通过 messages.value 获取代理引用，确保 Vue 响应式追踪
    const getAssistantMsg = () => {
      const last = messages.value[messages.value.length - 1]
      return last?.role === 'assistant' ? last : null
    }

    try {
      const token = getAuthToken()
      const response = await fetch(`${API_URL}/rag/query/stream-events`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          question: content || '请描述这张图片',
          doc_ids: docIds,
          image_id: imageId || undefined,
          conversation_id: currentConversation.value?.id,
        }),
      })

      if (!response.ok || !response.body) {
        throw new Error(`HTTP ${response.status}`)
      }

      const reader = response.body.getReader()

      await parseSSEStream(reader, (event) => {
        const msg = getAssistantMsg()
        if (!msg) return

        switch (event.type) {
          case 'plan':
            if (!msg.thinking) {
              msg.thinking = { steps: [], timeline: [], isComplete: false }
            }
            msg.thinking.plan = event
            msg.thinking.steps = event.steps.map(s => ({
              id: s.id,
              strategy: s.content || s.strategy,
              purpose: s.purpose,
              condition: s.condition,
              status: 'pending' as const,
            }))
            break
          case 'tool_call': {
            if (!msg.thinking) break
            let step = msg.thinking.steps.find(s => s.id === event.step_id)
            if (!step) {
              step = msg.thinking.steps.find(s => s.status === 'pending')
            }
            if (step) {
              step.status = 'running'
              step.toolCall = event
            }
            msg.thinking.timeline.push({
              id: Date.now().toString() + Math.random().toString(36).slice(2),
              type: 'tool_call',
              stepId: event.step_id,
              toolName: event.tool_name,
              arguments: event.arguments,
            })
            break
          }
          case 'tool_result': {
            if (!msg.thinking) break
            let step = msg.thinking.steps.find(s => s.id === event.step_id)
            if (!step) {
              step = msg.thinking.steps.find(
                s => s.status === 'running' && s.toolCall?.tool_name === event.tool_name,
              )
            }
            if (!step) {
              step = msg.thinking.steps.find(s => s.status === 'running')
            }
            if (step) {
              step.toolResult = event
            }
            msg.thinking.timeline.push({
              id: Date.now().toString() + Math.random().toString(36).slice(2),
              type: 'tool_result',
              stepId: event.step_id,
              summary: event.summary,
              success: event.success,
            })
            break
          }
          case 'thinking':
            if (!msg.thinking) {
              msg.thinking = { steps: [], timeline: [], isComplete: false }
            }
            if (event.category === 'plan') {
              msg.thinking.planThought = event.content
            } else {
              msg.thinking.timeline.push({
                id: Date.now().toString() + Math.random().toString(36).slice(2),
                type: 'thinking',
                content: event.content,
              })
            }
            break
          case 'step_done':
            if (!msg.thinking) break
            {
              const step = msg.thinking.steps.find(s => s.id === event.step_id)
              if (step && step.status !== 'error') {
                step.status = 'done'
              }
            }
            break
          case 'content':
            msg.content += event.chunk
            break
          case 'done':
            msg.isStreaming = false
            if (msg.thinking) msg.thinking.isComplete = true
            loading.value = false
            break
          case 'error':
            msg.content += `\n\n[错误] ${event.message}`
            msg.isStreaming = false
            if (msg.thinking) msg.thinking.isComplete = true
            loading.value = false
            break
        }
      })

      // Ensure streaming flag is cleared if done event was missed
      const finalMsg = getAssistantMsg()
      if (finalMsg) {
        finalMsg.isStreaming = false
        if (finalMsg.thinking) finalMsg.thinking.isComplete = true
      }
    } catch (error: any) {
      console.error('Send message failed:', error)
      const msg = getAssistantMsg()
      if (msg) {
        msg.content += '\n\n[错误] 连接失败，请重试'
        msg.isStreaming = false
        if (msg.thinking) msg.thinking.isComplete = true
      }
    } finally {
      loading.value = false
      traceStore.finishStreaming()
      // 兜底：确保最后一条 assistant 消息的 streaming 状态被清除
      const last = messages.value[messages.value.length - 1]
      if (last?.role === 'assistant' && last.isStreaming) {
        last.isStreaming = false
        if (last.thinking) last.thinking.isComplete = true
      }
      // 新对话生成标题（异步，不阻塞）
      if (currentConversation.value && messages.value.filter(m => m.role === 'user').length === 1) {
        const userMsg = messages.value.find(m => m.role === 'user')
        if (userMsg && currentConversation.value.title === '新对话') {
          generateTitle(currentConversation.value.id, userMsg.content)
        }
      }
    }
  }

  const generateTitle = async (conversationId: string, firstMessage: string) => {
    try {
      const response = await axios.post(
        `${API_URL}/conversations/${conversationId}/generate-title`,
        null,
        {
          params: { first_message: firstMessage },
        }
      )
      const newTitle = response.data.title
      if (currentConversation.value?.id === conversationId) {
        currentConversation.value.title = newTitle
      }
      const conv = conversations.value.find(c => c.id === conversationId)
      if (conv) {
        conv.title = newTitle
      }
    } catch (error) {
      console.error('Generate title failed:', error)
    }
  }

  const deleteConversation = async (conversationId: string) => {
    await axios.delete(`${API_URL}/conversations/${conversationId}`)
    conversations.value = conversations.value.filter(c => c.id !== conversationId)

    if (currentConversation.value?.id === conversationId) {
      currentConversation.value = null
      messages.value = []
    }
  }

  // ========== File Upload ==========

  const uploadAttachment = async (file: File, conversationId?: string | null) => {
    if (!conversationId) {
      // Create conversation first if none exists
      const response = await axios.post(`${API_URL}/conversations`, {
        title: '新对话',
      })
      currentConversation.value = response.data
      conversations.value.unshift(response.data)
      conversationId = response.data.id
    }

    const formData = new FormData()
    formData.append('file', file)

    const token = getAuthToken()
    const response = await axios.post(
      `${API_URL}/documents/conversations/${conversationId}/attachments`,
      formData,
      {
        headers: {
          'Content-Type': 'multipart/form-data',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      }
    )

    const { doc_id, status } = response.data

    // Poll until processing completes
    if (status === 'pending' || status === 'processing') {
      await pollDocumentStatus(doc_id)
    }

    return response.data
  }

  // ========== Image Upload ==========

  const uploadImage = async (file: File) => {
    const formData = new FormData()
    formData.append('file', file)

    const token = getAuthToken()
    const response = await axios.post(
      `${API_URL}/images/upload`,
      formData,
      {
        headers: {
          'Content-Type': 'multipart/form-data',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      }
    )

    if (!response.data.success) {
      throw new Error(response.data.detail || '上传失败')
    }

    return response.data.data  // { image_id, url, media_type }
  }

  const pollDocumentStatus = async (docId: string, maxAttempts = 30): Promise<string> => {
    const token = getAuthToken()
    for (let i = 0; i < maxAttempts; i++) {
      const response = await axios.get(`${API_URL}/documents/${docId}/status`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      const { status, error_message } = response.data

      if (status === 'completed') return status
      if (status === 'error') throw new Error(error_message || '文档处理失败')

      await new Promise(r => setTimeout(r, 2000))
    }
    throw new Error('文档处理超时')
  }

  return {
    conversations,
    currentConversation,
    messages,
    loading,
    fetchConversations,
    createConversation,
    selectConversation,
    sendMessage,
    deleteConversation,
    generateTitle,
    uploadAttachment,
    uploadImage,
    pollDocumentStatus,
  }
})
