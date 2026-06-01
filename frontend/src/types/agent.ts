export interface PlanStep {
  id: string
  strategy: string
  purpose: string
  condition?: string
}

export interface AgentEvent {
  type: string
  timestamp?: number
}

export interface PlanEvent extends AgentEvent {
  type: 'plan'
  steps: PlanStep[]
}

export interface ToolCallEvent extends AgentEvent {
  type: 'tool_call'
  step_id?: string
  tool_name: string
  arguments?: Record<string, any>
}

export interface ToolResultEvent extends AgentEvent {
  type: 'tool_result'
  step_id?: string
  tool_name: string
  success: boolean
  summary: string
  result?: any
  is_error: boolean
}

export interface ThinkingEvent extends AgentEvent {
  type: 'thinking'
  content: string
  category?: 'plan' | 'step'
}

export interface StepDoneEvent extends AgentEvent {
  type: 'step_done'
  step_id: string
}

export interface ContentEvent extends AgentEvent {
  type: 'content'
  chunk: string
}

export interface DoneEvent extends AgentEvent {
  type: 'done'
  model_used: string
  token_usage: Record<string, number>
  duration_ms: number
  trace_id?: string
}

export interface ErrorEvent extends AgentEvent {
  type: 'error'
  message: string
  step_id?: string
}

export type AgentStreamEvent =
  | PlanEvent
  | ToolCallEvent
  | ToolResultEvent
  | ThinkingEvent
  | StepDoneEvent
  | ContentEvent
  | DoneEvent
  | ErrorEvent

export interface StepState {
  id: string
  strategy: string
  purpose: string
  status: 'pending' | 'running' | 'done' | 'error'
  toolCall?: ToolCallEvent
  toolResult?: ToolResultEvent
}

export interface TimelineItem {
  id: string
  type: 'thinking' | 'tool_call' | 'tool_result'
  stepId?: string
  content?: string
  toolName?: string
  arguments?: Record<string, any>
  summary?: string
  success?: boolean
}

export interface ThinkingProcess {
  plan?: PlanEvent
  planThought?: string
  steps: StepState[]
  timeline: TimelineItem[]
  isComplete: boolean
}

export interface ToolCallInfo {
  id: string
  name: string
  arguments: Record<string, any>
}

export interface AssistantInteraction {
  type: 'assistant'
  round: number
  model: string
  content: string
  reasoning: string | null
  tool_calls: ToolCallInfo[]
  usage: Record<string, number>
  duration_ms: number
}

export interface ToolResultInteraction {
  type: 'tool_result'
  tool_name: string
  tool_call_id: string
  content: string
  content_truncated: boolean
  is_error: boolean
  summary: string
}

export type Interaction = AssistantInteraction | ToolResultInteraction

export interface TurnStats {
  llm_calls: number
  tool_calls: number
  tokens: number
  duration_ms: number
}

export interface Turn {
  turn_id: number
  user_message: string
  interactions: Interaction[]
  stats: TurnStats
}

export interface TraceSummary {
  total_turns: number
  total_llm_calls: number
  total_tool_calls: number
  total_tokens: number
  total_duration_ms: number
  models_used: string[]
}

export interface TraceResponse {
  conversation_id: string
  title: string
  turns: Turn[]
  summary: TraceSummary
}
