import axios from 'axios'
import type { TraceResponse } from '@/types/agent'

const API_URL = '/api/v1'

export async function getConversationTurns(conversationId: string): Promise<TraceResponse> {
  const response = await axios.get<TraceResponse>(
    `${API_URL}/conversations/${conversationId}/turns`
  )
  return response.data
}
