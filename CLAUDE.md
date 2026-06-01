# PROJECT KNOWLEDGE BASE

**Generated:** 2026-04-28
**Commit:** N/A
**Branch:** N/A

## OVERVIEW

AI Assistant Agent — full-stack RAG QA system with ReAct agent orchestration. Backend: Python/FastAPI (async). Frontend: Vue 3 + TypeScript + Element Plus. Storage: PostgreSQL+pgvector, Qdrant, Redis/arq.

## STRUCTURE

```
./
├── backend/           # FastAPI app — REST API, RAG, agent orchestration, MCP server
├── frontend/          # Vue 3 SPA — chat UI, knowledge management, admin dashboard
├── docs/              # requirements.md (full project spec)
├── sessions/          # JSONL-based conversation persistence
├── uploads/           # File uploads (documents)
└── docker-compose.yml # Full stack orchestration (DB, Redis, Qdrant, Tika, backend, worker)
```

## WHERE TO LOOK

| Task | Location | Notes |
|------|----------|-------|
| Agent orchestration (ReAct loop) | `backend/services/agent/` | orchestrator → executor (ReAct) → session |
| API routes | `backend/api/v1/` | auth, rag, kb, documents, conversations, admin, web_pages |
| Application config | `backend/core/config.py` | Pydantic BaseSettings, .env driven |
| LLM integration | `backend/services/llm/` | Provider chain fallback (DeepSeek→SiliconFlow), embeddings, rerank |
| Knowledge retrieval | `backend/services/conversation/rag_service.py` | embed → hybrid search → rerank |
| Database models | `backend/models/` | SQLAlchemy async ORM, pgvector |
| Background tasks | `backend/core/worker.py` + `document_tasks.py` | arq (not Celery) |
| Chat UI | `frontend/src/views/chat/ChatView.vue` | SSE streaming, markdown rendering |
| Frontend routing | `frontend/src/router/index.ts` | auth guard, lazy-loaded views |
| State management | `frontend/src/stores/` | Pinia: auth.ts, chat.ts |
| MCP tools | `backend/services/mcp/` + `backend/mcp_server/` | Tool registration, game server example |
| System prompts | `backend/prompts/` | agent_system.txt, executor.txt, planner.txt, etc. |

## CODE MAP

| Symbol | Type | Location | Role |
|--------|------|----------|------|
| `ChatOrchestrator` | class | `backend/services/agent/orchestrator.py` | Entry point: retrieval → ReAct loop, SSE streaming |
| `Executor` | class | `backend/services/agent/executor.py` | ReAct loop: LLM ↔ tool calls (max 10 rounds) |
| `AgentSession` | class | `backend/services/agent/session.py` | JSONL-based conversation state (not DB) |
| `LLMService` | class | `backend/services/llm/llm_service.py` | Thin facade over provider chain (ChainRunner) |
| `ChainRunner` | class | `backend/services/llm/chain.py` | Linear model chain fallback (A→B→C) |
| `OpenAICompatProvider` | class | `backend/services/llm/providers/openai_compat.py` | OpenAI-compatible API provider (DeepSeek, SiliconFlow) |
| `AnthropicProvider` | class | `backend/services/llm/providers/anthropic.py` | Anthropic native API provider |
| `RetrievalService` | class | `backend/services/conversation/rag_service.py` | RAG pipeline: embed→search→rerank |
| `Settings` | class | `backend/core/config.py` | Central config, env-driven |
| `Base` | class | `backend/core/database.py` | SQLAlchemy declarative base |
| `AgentStreamEvent` | union | `backend/schemas/rag.py` | SSE event types: plan, tool_call, tool_result, content, done, error |
| `useAuthStore` | store | `frontend/src/stores/auth.ts` | Auth state + guest mode |

## CONVENTIONS

- **Pydantic v2** throughout (`.model_dump_json()`, `BaseSettings` from `pydantic_settings`)
- **Guest mode**: Set `ALLOW_GUEST_LOGIN=true` for single-user deployment — bypasses real auth
- **arq, not Celery**: Python async-native task queue. Worker: `python -m arq core.worker.WorkerSettings`
- **Loguru** logging with trace context injection (`trace_id`, `span_id` in log extras)
- **JSONL sessions**: Conversation history persisted to `sessions/{id}.jsonl`, not DB-dependent
- **SQLAlchemy async only** — all DB access via `AsyncSession`, no sync paths
- **String UUIDs** for all model primary keys
- **Frontend**: Vue 3 Composition API (`<script setup>`), Element Plus with Chinese locale, path alias `@/` → `src/`
- **API proxy**: Vite dev server proxies `/api` → `http://localhost:8001`
- **No LangChain**: Direct SDK calls for all LLM interactions (OpenAI/Anthropic)
- **.env overrides system env**: `load_dotenv(".env", override=True)` in config
- **Backend restart required**: 修改后端代码或 `.env` 配置后，必须重启 uvicorn 服务才能生效。Python 不会热加载代码变更（除非开启 `--reload`），`.env` 文件在启动时读取一次

## ANTI-PATTERNS (THIS PROJECT)

- **NEVER** use LangChain or similar heavy LLM frameworks — direct SDK only
- **NEVER** use sync DB operations — all SQLAlchemy is async
- **NEVER** use Pydantic v1 patterns — this project is v2 throughout
- **NEVER** commit `.env` with real secrets — use `.env.example`
- **DO NOT** use Celery — arq is the task queue
- **DO NOT** re-add Planner to the agent flow — ReAct loop is the canonical path

## UNIQUE STYLES

- Agent event streaming pattern: `ThinkingEvent → ToolCallEvent → ToolResultEvent → ContentEvent → DoneEvent`
- Lazy-loaded `MCPManager` via `_ensure_mcp_manager()` in executor
- `PromptService.get_prompt("name")` for template loading from `backend/prompts/*.txt`
- `LLM_CHAIN` env var: linear model chain (`provider:model:timeout,...`), auto-fallback on failure
- `ConversationMessage` wrapper bridging between `AgentSession` messages and LLM-format messages
- `SpanInfo` dataclass + `TraceContext` contextvar for per-request tracing

## ENVIRONMENT

- **Python:** `D:\conda\envs\assistant-agent\python.exe` (conda env: `assistant-agent`, Python 3.12.13)
- **Node:** system default
- All backend commands must use this Python path

## NOTES

- Backend runs on **port 8001** by default (config.py), not 8000 (Docker). Docker overrides via env.
- Guest user ID is hardcoded as `"guest-user"` — must exist in DB for foreign key constraints.
- `score_threshold` defaults to `0.0` because RRF scores are rank-based (~0.01-0.03), not cosine similarity.
- Session compression: `AgentSession.maybe_compress()` triggers when context > 4500 tokens, extracts structured facts.
- MCP server config lives in `backend/mcp_server/` and `backend/mcp_servers.json`.
