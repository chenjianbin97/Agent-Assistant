# Agent Trace — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a conversation-level agent-LLM interaction tracing API with grouped turn data, and a standalone debug/audit frontend page with summary statistics.

**Architecture:** Add `get_turns()` to `AgentSession` that groups JSONL messages into turns (user → assistant + tool → final answer). Expose via `GET /conversations/{id}/turns`. Frontend TraceView page with StatsCards + collapsible TurnPanels + InteractionItems.

**Tech Stack:** Python 3.12 (FastAPI, Pydantic v2), Vue 3 + TypeScript + Element Plus, axios

---

### Task 1: AgentSession.get_turns() — turn grouping logic

**Files:**
- Modify: `backend/services/agent/session.py`
- Create: `backend/tests/test_trace.py`

- [ ] **Step 1: Write failing tests**

Create `backend/tests/test_trace.py`:

```python
"""Tests for AgentSession turn grouping."""
import json
import tempfile
import os
from pathlib import Path
from services.agent.session import AgentSession


class TestGetTurns:
    def setup_method(self):
        self.tmpdir = tempfile.mkdtemp()
        AgentSession.SESSION_DIR = Path(self.tmpdir)

    def _write_jsonl(self, cid, messages):
        filepath = Path(self.tmpdir) / f"{cid}.jsonl"
        with open(filepath, "w", encoding="utf-8") as f:
            for msg in messages:
                f.write(json.dumps(msg, ensure_ascii=False) + "\n")

    def test_empty_session(self):
        session = AgentSession("empty-cid")
        turns = session.get_turns()
        assert turns == []

    def test_single_turn_no_tools(self):
        self._write_jsonl("cid1", [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi!", "model": "deepseek-chat",
             "tool_calls": [], "reasoning": None, "usage": {"total_tokens": 50}},
        ])
        session = AgentSession("cid1")
        turns = session.get_turns()
        assert len(turns) == 1
        t = turns[0]
        assert t["user_message"] == "Hello"
        assert len(t["interactions"]) == 1
        assert t["interactions"][0]["type"] == "assistant"
        assert t["interactions"][0]["content"] == "Hi!"
        assert t["stats"]["llm_calls"] == 1
        assert t["stats"]["tokens"] == 50

    def test_turn_with_tool_calls(self):
        self._write_jsonl("cid2", [
            {"role": "user", "content": "Search Python"},
            {"role": "assistant", "content": "", "model": "deepseek-chat",
             "tool_calls": [{"id": "c1", "name": "web_search",
              "arguments": {"q": "Python"}}],
             "reasoning": None, "usage": {"total_tokens": 100}},
            {"role": "tool", "content": '{"results": ["a","b"]}',
             "tool_call_id": "c1", "tool_name": "web_search", "is_error": False},
            {"role": "assistant", "content": "Found 2 results", "model": "deepseek-chat",
             "tool_calls": [], "reasoning": "need to summarize",
             "usage": {"total_tokens": 80}},
        ])
        session = AgentSession("cid2")
        turns = session.get_turns()
        assert len(turns) == 1
        t = turns[0]
        assert len(t["interactions"]) == 3
        # Round 1: assistant with tool_call
        i0 = t["interactions"][0]
        assert i0["type"] == "assistant"
        assert i0["round"] == 1
        assert len(i0["tool_calls"]) == 1
        assert i0["tool_calls"][0]["name"] == "web_search"
        # Tool result
        i1 = t["interactions"][1]
        assert i1["type"] == "tool_result"
        assert i1["tool_name"] == "web_search"
        # Round 2: assistant final
        i2 = t["interactions"][2]
        assert i2["type"] == "assistant"
        assert i2["round"] == 2
        assert i2["reasoning"] == "need to summarize"
        assert i2["content"] == "Found 2 results"
        # Stats
        assert t["stats"]["llm_calls"] == 2
        assert t["stats"]["tool_calls"] == 1
        assert t["stats"]["tokens"] == 180

    def test_multiple_turns(self):
        self._write_jsonl("cid3", [
            {"role": "user", "content": "Q1"},
            {"role": "assistant", "content": "A1", "model": "m", "tool_calls": [],
             "reasoning": None, "usage": {"total_tokens": 10}},
            {"role": "user", "content": "Q2"},
            {"role": "assistant", "content": "A2", "model": "m", "tool_calls": [],
             "reasoning": None, "usage": {"total_tokens": 20}},
        ])
        session = AgentSession("cid3")
        turns = session.get_turns()
        assert len(turns) == 2
        assert turns[0]["user_message"] == "Q1"
        assert turns[1]["user_message"] == "Q2"

    def test_skips_leading_non_user(self):
        """Compressed facts lead with system messages — should be skipped."""
        self._write_jsonl("cid4", [
            {"role": "system", "content": "compressed facts",
             "extra": {"_source": "compressed_facts"}},
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi!", "model": "m", "tool_calls": [],
             "reasoning": None, "usage": {"total_tokens": 10}},
        ])
        session = AgentSession("cid4")
        turns = session.get_turns()
        assert len(turns) == 1
        assert turns[0]["user_message"] == "Hello"
```

Run:
```bash
cd backend && D:\conda\envs\assistant-agent\python.exe -m pytest tests/test_trace.py -v
```
Expected: FAIL — `get_turns` not defined.

- [ ] **Step 2: Add `_summarize_for_trace` static method**

In `backend/services/agent/session.py`, add after the `_summarize_tool_result` equivalent logic (we'll inline it):

```python
    @staticmethod
    def _summarize_for_trace(content: str, is_error: bool) -> str:
        """生成 trace 用的工具结果摘要（复用 executor 逻辑）"""
        import json as _json
        if is_error:
            return f"执行失败: {content[:200]}"
        try:
            data = _json.loads(content)
            if isinstance(data, list):
                return f"返回 {len(data)} 条结果"
            if isinstance(data, dict):
                if "results" in data and isinstance(data["results"], list):
                    return f"返回 {len(data['results'])} 条结果"
                if "count" in data:
                    return f"返回 {data['count']} 条结果"
                if "success" in data:
                    return "执行成功" if data["success"] else "执行失败"
        except Exception:
            pass
        text = content.replace("\n", " ").strip()
        if len(text) > 120:
            return text[:120] + "..."
        return text or "执行完成"
```

- [ ] **Step 3: Add `get_turns()` and `_finalize_turns()` methods**

In `backend/services/agent/session.py`, add after `_summarize_for_trace`:

```python
    def get_turns(self) -> list:
        """将消息按 USER 分界，组织为轮次列表。

        Returns:
            [{"user_message": str, "interactions": [...], "stats": {...}}, ...]
        """
        from schemas.llm import MessageRole

        turns: list = []
        current_turn: dict | None = None
        assistant_count = 0

        for msg in self.messages:
            if msg.role == MessageRole.USER:
                if current_turn:
                    turns.append(current_turn)
                current_turn = {"user_message": msg.content, "interactions": []}
                assistant_count = 0
                continue

            if current_turn is None:
                continue

            if msg.role == MessageRole.ASSISTANT:
                assistant_count += 1
                interaction = {
                    "type": "assistant",
                    "round": assistant_count,
                    "model": msg.model or "",
                    "content": msg.content or "",
                    "reasoning": msg.reasoning,
                    "tool_calls": [
                        {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
                        for tc in (msg.tool_calls or [])
                    ],
                    "usage": msg.usage or {},
                    "duration_ms": msg.extra.get("duration_ms", 0),
                }
                current_turn["interactions"].append(interaction)

            elif msg.role == MessageRole.TOOL:
                content = msg.content or ""
                truncated = len(content) > 2000
                current_turn["interactions"].append({
                    "type": "tool_result",
                    "tool_name": msg.tool_name or "",
                    "tool_call_id": msg.tool_call_id or "",
                    "content": content[:2000] if truncated else content,
                    "content_truncated": truncated,
                    "is_error": msg.is_error,
                    "summary": self._summarize_for_trace(content, msg.is_error),
                })

        if current_turn:
            turns.append(current_turn)

        return self._finalize_turns(turns)

    @staticmethod
    def _finalize_turns(turns: list) -> list:
        """计算每轮和全局统计。"""
        all_models = set()
        total_llm = 0
        total_tool = 0
        total_tokens = 0
        total_ms = 0

        for t in turns:
            llm_calls = 0
            tool_calls = 0
            tokens = 0
            ms = 0
            for ix in t["interactions"]:
                if ix["type"] == "assistant":
                    llm_calls += 1
                    tokens += ix["usage"].get("total_tokens", 0)
                    ms += ix.get("duration_ms", 0)
                    if ix["model"]:
                        all_models.add(ix["model"])
                elif ix["type"] == "tool_result":
                    tool_calls += 1
            t["stats"] = {
                "llm_calls": llm_calls,
                "tool_calls": tool_calls,
                "tokens": tokens,
                "duration_ms": ms,
            }
            total_llm += llm_calls
            total_tool += tool_calls
            total_tokens += tokens
            total_ms += ms

        # Attach summary to the last turn's stats for easy access
        # (caller aggregates or we return separately)
        return turns, {
            "total_turns": len(turns),
            "total_llm_calls": total_llm,
            "total_tool_calls": total_tool,
            "total_tokens": total_tokens,
            "total_duration_ms": total_ms,
            "models_used": sorted(all_models),
        }
```

**IMPORTANT:** Update the return type of `get_turns()`. Since we need to return both turns and summary, change the return to `tuple[list, dict]`:

```python
    def get_turns(self):
        ...
        turns, summary = self._finalize_turns(turns)
        return turns, summary
```

Actually, keep the method clean — return `list` from `get_turns()` but call `_finalize_turns` inside. Let `get_turns()` return just the list and add a separate `get_trace()` method that returns the full response:

Wait, the spec says the API returns `{turns: [...], summary: {...}}`. So `get_turns` should return the full dict. Let me restructure:

Replace the `get_turns` body to call `_finalize_turns` and return both:

At the end of `get_turns()`:
```python
    if current_turn:
        turns.append(current_turn)
    turns, summary = self._finalize_turns(turns)
    return {"turns": turns, "summary": summary}
```

- [ ] **Step 4: Run tests**

```bash
cd backend && D:\conda\envs\assistant-agent\python.exe -m pytest tests/test_trace.py -v
```

Expected: 5 tests pass.

---

### Task 2: Backend — API route + response schema + conversation entry

**Files:**
- Create: `backend/schemas/trace.py`
- Modify: `backend/api/v1/conversation.py`

- [ ] **Step 1: Create response schemas**

Create `backend/schemas/trace.py`:

```python
"""Trace schemas for agent-LLM interaction tracing."""
from typing import List, Dict, Any, Optional
from pydantic import BaseModel


class ToolCallSchema(BaseModel):
    id: str
    name: str
    arguments: Dict[str, Any]


class AssistantInteraction(BaseModel):
    type: str = "assistant"
    round: int
    model: str
    content: str
    reasoning: Optional[str] = None
    tool_calls: List[ToolCallSchema] = []
    usage: Dict[str, int] = {}
    duration_ms: int = 0


class ToolResultInteraction(BaseModel):
    type: str = "tool_result"
    tool_name: str
    tool_call_id: str
    content: str
    content_truncated: bool = False
    is_error: bool = False
    summary: str


class TurnStats(BaseModel):
    llm_calls: int
    tool_calls: int
    tokens: int
    duration_ms: int


class TurnSchema(BaseModel):
    turn_id: int
    user_message: str
    interactions: List[Dict[str, Any]]
    stats: TurnStats


class TraceSummary(BaseModel):
    total_turns: int
    total_llm_calls: int
    total_tool_calls: int
    total_tokens: int
    total_duration_ms: int
    models_used: List[str]


class TraceResponse(BaseModel):
    conversation_id: str
    title: str
    turns: List[TurnSchema]
    summary: TraceSummary
```

- [ ] **Step 2: Add API route**

In `backend/api/v1/conversation.py`, add a new route after the existing `GET /{conversation_id}` route (around line 90):

```python
@router.get("/{conversation_id}/turns", response_model=TraceResponse)
async def get_conversation_turns(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Get agent-LLM interaction trace grouped by turns."""
    conversation = await ConversationService.get_conversation_by_id(db, conversation_id)
    if not conversation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    if conversation.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    session = AgentSession(conversation_id)
    if not session.messages:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No interaction data for this conversation")

    data = session.get_turns()
    turns = data["turns"]
    summary = data["summary"]

    # Add turn_id
    for i, t in enumerate(turns):
        t["turn_id"] = i + 1

    return TraceResponse(
        conversation_id=conversation_id,
        title=conversation.title or "",
        turns=turns,
        summary=summary,
    )
```

Add the import for `TraceResponse` at the top of the file:

```python
from schemas.trace import TraceResponse
```

- [ ] **Step 3: Verify API**

```bash
curl -s http://localhost:8001/api/v1/conversations/test-id/turns 2>&1 | head -3
```

Expected: 404 or 401 (endpoint exists, responds)

---

### Task 3: Frontend — API module + router

**Files:**
- Create: `frontend/src/api/trace.ts`
- Modify: `frontend/src/router/index.ts`
- Modify: `frontend/src/types/agent.ts`

- [ ] **Step 1: Add TypeScript types**

In `frontend/src/types/agent.ts`, append:

```typescript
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
```

- [ ] **Step 2: Create API module**

Create `frontend/src/api/trace.ts`:

```typescript
import axios from 'axios'
import type { TraceResponse } from '@/types/agent'

const API_URL = '/api/v1'

export async function getConversationTurns(conversationId: string): Promise<TraceResponse> {
  const response = await axios.get<TraceResponse>(
    `${API_URL}/conversations/${conversationId}/turns`
  )
  return response.data
}
```

- [ ] **Step 3: Add route**

In `frontend/src/router/index.ts`, add a new child route under the Layout:

```typescript
{
  path: 'conversations/:id/trace',
  name: 'Trace',
  component: () => import('@/views/trace/TraceView.vue'),
},
```

---

### Task 4: Frontend — StatsCards component

**Files:**
- Create: `frontend/src/views/trace/StatsCards.vue`

- [ ] **Step 1: Create StatsCards.vue**

Create `frontend/src/views/trace/StatsCards.vue`:

```vue
<template>
  <div class="stats-row">
    <el-card class="stat-card">
      <div class="stat-value">{{ summary.total_turns }}</div>
      <div class="stat-label">总轮次</div>
    </el-card>
    <el-card class="stat-card">
      <div class="stat-value">{{ summary.total_llm_calls }}</div>
      <div class="stat-label">LLM 调用</div>
    </el-card>
    <el-card class="stat-card">
      <div class="stat-value">{{ summary.total_tool_calls }}</div>
      <div class="stat-label">工具调用</div>
    </el-card>
    <el-card class="stat-card">
      <div class="stat-value">{{ formatTokens(summary.total_tokens) }}</div>
      <div class="stat-label">Token 消耗</div>
    </el-card>
    <div class="models-row">
      <span class="models-label">模型使用：</span>
      <el-tag v-for="m in summary.models_used" :key="m" size="small">{{ m }}</el-tag>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { TraceSummary } from '@/types/agent'

defineProps<{ summary: TraceSummary }>()

function formatTokens(n: number): string {
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k'
  return String(n)
}
</script>

<style scoped>
.stats-row {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 20px;
}
.stat-card {
  flex: 1;
  min-width: 120px;
  text-align: center;
}
.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: var(--el-color-primary);
}
.stat-label {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  margin-top: 4px;
}
.models-row {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}
.models-label {
  color: var(--el-text-color-secondary);
}
</style>
```

---

### Task 5: Frontend — InteractionItem component

**Files:**
- Create: `frontend/src/views/trace/InteractionItem.vue`

- [ ] **Step 1: Create InteractionItem.vue**

Create `frontend/src/views/trace/InteractionItem.vue`:

```vue
<template>
  <div class="interaction-item" :class="interaction.type">
    <!-- Assistant interaction -->
    <template v-if="interaction.type === 'assistant'">
      <div class="ii-header">
        <el-tag size="small" type="primary">Round {{ (interaction as any).round }}</el-tag>
        <span class="ii-model">{{ (interaction as any).model }}</span>
        <span class="ii-meta">{{ formatTokens((interaction as any).usage.total_tokens || 0) }}tk</span>
        <span class="ii-meta">{{ formatMs((interaction as any).duration_ms) }}</span>
      </div>

      <div v-if="(interaction as any).reasoning" class="ii-reasoning">
        <el-text size="small" type="info">💭 思考：{{ (interaction as any).reasoning }}</el-text>
      </div>

      <div v-if="(interaction as any).tool_calls?.length" class="ii-tools">
        <div v-for="tc in (interaction as any).tool_calls" :key="tc.id" class="ii-tool-call">
          <el-text tag="strong" size="small">🔧 {{ tc.name }}</el-text>
          <el-input
            :model-value="JSON.stringify(tc.arguments, null, 2)"
            type="textarea"
            :rows="2"
            readonly
            size="small"
          />
        </div>
      </div>

      <div v-if="(interaction as any).content" class="ii-content">
        <el-text size="small">{{ (interaction as any).content }}</el-text>
      </div>
    </template>

    <!-- Tool result interaction -->
    <template v-if="interaction.type === 'tool_result'">
      <div class="ii-header">
        <el-tag size="small" :type="(interaction as any).is_error ? 'danger' : 'success'">
          结果
        </el-tag>
        <span class="ii-model">{{ (interaction as any).tool_name }}</span>
        <span class="ii-summary">{{ (interaction as any).summary }}</span>
      </div>
      <el-collapse-transition>
        <div v-if="expanded" class="ii-tool-content">
          <el-input
            :model-value="(interaction as any).content"
            type="textarea"
            :rows="5"
            readonly
            size="small"
          />
          <el-text v-if="(interaction as any).content_truncated" size="small" type="warning">
            内容已截断（超过2000字符）
          </el-text>
        </div>
      </el-collapse-transition>
      <el-button
        v-if="(interaction as any).content && (interaction as any).content.length > 80"
        text
        size="small"
        @click="expanded = !expanded"
      >
        {{ expanded ? '收起详情' : '展开详情' }}
      </el-button>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { Interaction } from '@/types/agent'

defineProps<{ interaction: Interaction }>()
const expanded = ref(false)

function formatTokens(n: number): string {
  if (n >= 1000) return (n / 1000).toFixed(1) + 'k'
  return String(n)
}

function formatMs(ms: number): string {
  if (ms >= 1000) return (ms / 1000).toFixed(1) + 's'
  return ms + 'ms'
}
</script>

<style scoped>
.interaction-item {
  padding: 12px 16px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}
.interaction-item:last-child { border-bottom: none; }
.ii-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
}
.ii-model { font-size: 13px; color: var(--el-text-color-secondary); }
.ii-meta { font-size: 12px; color: var(--el-text-color-placeholder); }
.ii-summary { font-size: 13px; }
.ii-reasoning { margin: 6px 0; }
.ii-tools { margin: 6px 0; }
.ii-tool-call { margin: 4px 0; }
.ii-content { margin-top: 6px; }
.ii-tool-content { margin: 8px 0; }
</style>
```

---

### Task 6: Frontend — TurnPanel + TurnList components

**Files:**
- Create: `frontend/src/views/trace/TurnPanel.vue`
- Create: `frontend/src/views/trace/TurnList.vue`

- [ ] **Step 1: Create TurnPanel.vue**

Create `frontend/src/views/trace/TurnPanel.vue`:

```vue
<template>
  <el-collapse-item :name="turn.turn_id">
    <template #title>
      <div class="turn-title">
        <strong>Turn {{ turn.turn_id }}</strong>
        <span class="turn-preview">{{ turn.user_message.slice(0, 60) }}{{ turn.user_message.length > 60 ? '...' : '' }}</span>
        <span class="turn-stats">
          {{ turn.stats.llm_calls }} LLM · {{ turn.stats.tool_calls }} 工具 · {{ formatMs(turn.stats.duration_ms) }}
        </span>
      </div>
    </template>
    <div class="turn-user-msg">
      <el-text tag="div" size="small" type="info">💬 {{ turn.user_message }}</el-text>
    </div>
    <InteractionItem
      v-for="(ix, idx) in turn.interactions"
      :key="idx"
      :interaction="ix"
    />
  </el-collapse-item>
</template>

<script setup lang="ts">
import type { Turn } from '@/types/agent'
import InteractionItem from './InteractionItem.vue'

defineProps<{ turn: Turn }>()

function formatMs(ms: number): string {
  if (ms >= 1000) return (ms / 1000).toFixed(1) + 's'
  return ms + 'ms'
}
</script>

<style scoped>
.turn-title {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
}
.turn-preview {
  color: var(--el-text-color-secondary);
  font-weight: normal;
  font-size: 13px;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.turn-stats {
  font-size: 12px;
  color: var(--el-text-color-placeholder);
  font-weight: normal;
  white-space: nowrap;
}
.turn-user-msg {
  padding: 8px 16px;
  background: var(--el-fill-color-light);
  border-radius: 6px;
  margin: 0 16px 12px;
}
</style>
```

- [ ] **Step 2: Create TurnList.vue**

Create `frontend/src/views/trace/TurnList.vue`:

```vue
<template>
  <el-collapse v-model="activeTurns">
    <TurnPanel v-for="turn in turns" :key="turn.turn_id" :turn="turn" />
  </el-collapse>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { Turn } from '@/types/agent'
import TurnPanel from './TurnPanel.vue'

defineProps<{ turns: Turn[] }>()
const activeTurns = ref<string[]>([])  // all collapsed by default
</script>
```

---

### Task 7: Frontend — TraceView page + entry point

**Files:**
- Create: `frontend/src/views/trace/TraceView.vue`
- Modify: `frontend/src/views/chat/ConversationDetail.vue` (or equivalent)

- [ ] **Step 1: Create TraceView.vue**

Create `frontend/src/views/trace/TraceView.vue`:

```vue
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
  margin: 0 auto;
  padding: 24px;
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
```

- [ ] **Step 2: Add entry button to conversation detail**

Find the conversation detail/messages view. The existing `ConversationDetail` page is rendered via the `ChatView.vue`. Add a button in the header area to navigate to trace. 

In the appropriate chat header component (where conversation title is shown), add:

```vue
<el-button text size="small" @click="$router.push(`/conversations/${currentConversationId}/trace`)">
  调试
</el-button>
```

Since the exact location depends on the chat UI layout, find the conversation title/header area in `frontend/src/views/chat/ChatView.vue` and add this button after the conversation title element.

---

### Task 8: Integration verification

- [ ] **Step 1: Run backend tests**

```bash
cd backend && D:\conda\envs\assistant-agent\python.exe -m pytest tests/test_trace.py tests/test_providers.py tests/test_executor.py -v
```

Expected: 33 tests pass (5 trace + 25 providers + 3 executor).

- [ ] **Step 2: Verify API endpoint**

Start the dev server and test:

```bash
curl -s http://localhost:8001/api/v1/conversations/<real-id>/turns | head -1
```

Or use the browser: navigate to a conversation, click "调试", verify the page renders.

- [ ] **Step 3: Verify frontend build**

```bash
cd frontend && npx vue-tsc --noEmit 2>&1 | head -20
```

Fix any TypeScript errors.
