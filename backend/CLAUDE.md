# Backend — AI Assistant Agent API

## OVERVIEW

FastAPI backend providing RAG QA, knowledge base management, document processing, agent orchestration (Plan→Execute), MCP tools, and user/auth. Async throughout.

## STRUCTURE

```
backend/
├── api/v1/            # REST routes (auth, rag, kb, documents, conversations, admin, web_pages)
├── core/              # Config, database, logging, tracing, worker, exceptions, job queue
├── models/            # SQLAlchemy ORM models (user, knowledge_base, conversation, system, trace, web_page)
├── schemas/           # Pydantic request/response schemas, SSE event types
├── services/          # Business logic — organized by domain
│   ├── agent/         # Orchestrator + Planner + Executor + Session (SEE agent/AGENTS.md)
│   ├── conversation/  # Conversation CRUD, RAG retrieval, message buffer
│   ├── knowledge/     # KB CRUD, document processing, vector store
│   ├── llm/           # LLM service, embeddings, rerank
│   ├── mcp/           # MCP tool manager and server config
│   ├── tools/         # PromptService, TraceService, WebPageService
│   └── user/          # Auth and user management
├── mcp_server/        # MCP server implementations (game server)
├── prompts/           # LLM system prompt templates (.txt)
├── tests/             # pytest tests (test_auth, test_knowledge_base, test_rag)
└── main.py            # FastAPI app entry — lifespan, CORS, route registration
```

## WHERE TO LOOK

| Task | Location | Notes |
|------|----------|-------|
| Add API route | `api/v1/` → register in `__init__.py` | Standard FastAPI router pattern |
| Change app config | `core/config.py` | Pydantic BaseSettings, add field → update `.env.example` |
| Add DB model | `models/` → register in `__init__.py` | String UUID PKs, import from `core.database.Base` |
| Add Pydantic schema | `schemas/` | v2 patterns: `model_dump_json()`, `from_attributes = True` |
| Add business logic | `services/` → register in `services/__init__.py` | Each submodule has its own `__init__.py` |
| Add background task | `core/document_tasks.py` → register in `core/worker.py` | arq, not Celery |
| Add LLM prompt | `prompts/` → load via `PromptService.get_prompt("name")` | `.txt` format |
| Tracing/logging | `core/tracing.py` + `core/logging.py` | `span()` context manager, Loguru with trace extras |
| Custom exception | `core/exceptions.py` | Extend `AppException` |

## CONVENTIONS

- **Config**: `get_settings()` cached singleton. `.env` overrides system env. Use `siliconflow_*` fields for SiliconFlow.
- **DB**: Always async — `AsyncSession`, `create_async_engine`. Session via `get_db()` FastAPI dependency.
- **API response**: `{success: bool, data: T, message: str}` via `BaseResponse[DataT]`. Errors: `{success: false, error: {code, message, details}}`
- **Auth**: JWT (`python-jose`) + `OAuth2PasswordBearer`. Guest mode: `token == "guest-token"` → bypass DB.
- **arq worker**: `WorkerSettings` class in `core/worker.py`. Enqueue via `get_arq_pool()` → `pool.enqueue_job()`.
- **Vector store**: Qdrant, collection name from `settings.qdrant_collection`. Cosine distance.
- **Embedding**: SiliconFlow by default (BAAI/bge-large-zh-v1.5). Configurable via env.
- **Rerank**: SiliconFlow BAAI/bge-reranker-large. Integrated into `RetrievalService.retrieve()`.

## ANTI-PATTERNS

- **NEVER** use sync SQLAlchemy — no `engine.connect()`, no `session.query()`
- **NEVER** use Pydantic v1 — `.dict()` → `.model_dump()`, `orm_mode` → `from_attributes`
- **NEVER** use Celery — arq only
- **NEVER** hardcode provider-specific logic — use `settings.llm_provider` switch
- **DO NOT** import from services circularly — use `services.__init__` for cross-domain imports


