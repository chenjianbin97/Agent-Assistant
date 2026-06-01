# Agent Orchestration

## OVERVIEW

Plan → Execute agent loop: Planner generates LLM-guided execution plans, Executor runs step-by-step tool-calling cycles, AgentSession persists conversation state to JSONL.

## STRUCTURE

```
agent/
├── orchestrator.py   # ChatOrchestrator — entry point, coordinates Plan→Execute, SSE streaming
├── planner.py        # Planner + Plan/PlanStep dataclasses — LLM-based step generation
├── executor.py       # Executor — runs per-step tool-calling loop with LLM
└── session.py        # AgentSession — JSONL persistence, context compression, message buffer
```

## WHERE TO LOOK

| Task | Location | Notes |
|------|----------|-------|
| Entry point (RAG query) | `orchestrator.py::chat()` | Non-streaming path |
| Entry point (streaming) | `orchestrator.py::chat_stream()` | Yields AgentEvents via SSE |
| Plan generation | `planner.py::plan()` | LLM call with planner prompt template |
| Tool execution loop | `executor.py::run()` / `run_stream()` | Per-step: system prompt → tool calls → results → next step |
| Session state | `session.py::AgentSession` | JSONL read/write, `maybe_compress()`, `get_for_llm()` |
| Agent event types | `schemas/rag.py` | PlanEvent, ToolCallEvent, ToolResultEvent, ThinkingEvent, ContentEvent, DoneEvent, ErrorEvent |

## CONVENTIONS

- **Plan dataclass pattern**: `Plan(goal, steps: List[PlanStep])` with `current_step` pointer. `is_complete` / `advance()` for iteration.
- **PlanStep**: `{id, purpose, content, condition?, depends_on?}` — purpose is the "why", content is the "what".
- **Lazy MCP manager**: Both `ChatOrchestrator` and `Executor` use `_ensure_mcp_manager()` for lazy init.
- **Step rendering**: `Executor._render_step_prompt()` injects plan state + conducted results into system prompt.
- **Session compression**: `AgentSession.maybe_compress()` triggers at 4500 tokens → extracts structured facts via LLM → saves to `.facts.json`.
- **Messages as AgentMessage**: `AgentMessage(role, content, tool_calls?, tool_call_id?)` — converts to/from OpenAI dict format.
- **Streaming separation**: `chat_stream()` yields typed `AgentEvent` objects. `stream_query()` yields raw token strings (simpler SSE path).

## ANTI-PATTERNS

- **NEVER** call tools directly — always go through `Executor.run()` or `run_stream()`
- **NEVER** skip planning — `ChatOrchestrator` always calls `Planner.plan()` before `Executor`
- **NEVER** read from DB for session state — `AgentSession` is the single source of truth for LLM history
- **DO NOT** modify `session.messages` directly — use `add_user()`, `add_assistant()`, `add_tool_result()`

## NOTES

- `ChatOrchestrator.chat()` is the non-streaming path used by legacy callers. `chat_stream()` emits structured SSE events consumed by frontend `ChatView.vue`.
- `Executor.run()` returns `(final_content, last_response_dict)`. `Executor.run_stream()` yields events.
- `AgentSession.SESSION_DIR` is `../../sessions/` relative to this file — shared with root-level `sessions/`.
- Context compression prompt is hardcoded in `session.py` (Chinese, game-domain focused). Adjust for general use.
