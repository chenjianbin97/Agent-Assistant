# AI Assistant Agent

Full-stack RAG QA system with ReAct agent orchestration. Ask questions, upload documents, and let the AI agent plan and execute multi-step reasoning — with real-time streaming, knowledge retrieval, and tool use.

## Features

- **🤖 ReAct Agent** — Plan → Execute loop with tool calling, progress visualization, and trace panel
- **📚 RAG Knowledge Base** — Upload documents (PDF, DOCX, Markdown, web pages), automatic chunking and vector indexing with BGE-M3 embeddings + BM25 hybrid search
- **💬 Streaming Chat** — SSE-based real-time streaming with typewriter effect, Markdown rendering, and syntax highlighting
- **🔧 Tool System** — Built-in tools + MCP (Model Context Protocol) server for extensible capabilities
- **🌐 Web Search** — Tavily-powered web search integration
- **🔐 Auth** — JWT authentication with optional guest mode for personal use
- **📊 Admin Dashboard** — System stats, service health, and configuration management
- **🎨 Modern UI** — Vue 3 + Element Plus, light card-style trace panel, responsive layout

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend** | Vue 3, TypeScript, Element Plus, Pinia, ECharts |
| **Backend** | Python, FastAPI (async), Uvicorn |
| **Database** | PostgreSQL + pgvector + ParadeDB (pg_search for BM25) |
| **Cache/Queue** | Redis + arq |
| **LLM** | OpenAI-compatible API, Anthropic Claude, SiliconFlow |
| **Embedding** | BGE-M3 (via SiliconFlow) |
| **Rerank** | BGE Reranker (via SiliconFlow) |
| **MCP** | fastmcp |

## Prerequisites

- **Docker** & **Docker Compose** — for PostgreSQL and Redis
- **Python 3.11+** — backend
- **Node.js 18+** — frontend

## Quick Start

### 1. Clone the repository

```bash
git clone git@github.com:chenjianbin97/Agent-Assistant.git
cd Agent-Assistant
```

### 2. Start infrastructure (PostgreSQL + Redis)

```bash
docker-compose up -d
```

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and fill in the required values:

```env
# Database
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:15432/assistant_agent

# Redis
REDIS_URL=redis://localhost:16379

# LLM Provider (choose one)
LLM_PROVIDER=openai
SILICOMFLOW_API_KEY=sk-your-key
SILICOMFLOW_MODEL=Qwen/Qwen2.5-7B-Instruct

# Embedding
SILICOMFLOW_EMBEDDING_API_KEY=sk-your-key
SILICOMFLOW_EMBEDDING_MODEL=BAAI/bge-m3

# Optional: Anthropic
# LLM_PROVIDER=anthropic
# ANTHROPIC_API_KEY=sk-ant-your-key

# Optional: Web Search
# TAVILY_API_KEY=tvly-your-key

# JWT Secret
SECRET_KEY=your-secret-key
```

### 4. Start the backend

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8001 --reload
```

### 5. Start the frontend

```bash
cd frontend
npm install
npm run dev
```

The app will be available at **http://localhost:3000**.

## Configuration

### LLM Provider Chain

The system supports a fallback chain of LLM providers. Set `LLM_CHAIN` in `.env`:

```env
LLM_CHAIN=anthropic:claude-sonnet-4-6:30,siliconflow:Qwen/Qwen2.5-7B-Instruct:15
```

Format: `provider:model:timeout_seconds` comma-separated. The agent tries providers in order, falling back on failure.

### Embedding & Rerank

Embedding and rerank are configured independently from the chat LLM:

| Config | Default |
|--------|---------|
| `SILICOMFLOW_EMBEDDING_MODEL` | `BAAI/bge-m3` |
| `SILICOMFLOW_RERANK_MODEL` | `BAAI/bge-reranker-large` |

## Project Structure

```
.
├── backend/                # FastAPI backend
│   ├── api/                # REST API routes
│   ├── agent/              # ReAct agent loop, runtime, session persistence
│   ├── llm/                # LLM service, embeddings, rerank
│   ├── tools/              # Built-in tools + MCP server
│   ├── knowledge/          # KB CRUD, document processing, vector store
│   ├── conversation/       # Conversation CRUD, RAG retrieval
│   ├── models/             # SQLAlchemy ORM models
│   ├── schemas/            # Pydantic request/response schemas
│   ├── auth/               # JWT auth and user management
│   ├── core/               # Config, database, logging, tracing, job queue
│   ├── prompts/            # LLM system prompt templates
│   └── main.py             # App entry point
├── frontend/               # Vue 3 SPA
│   └── src/
│       ├── views/          # Page components (chat, knowledge, admin, auth)
│       ├── components/     # Reusable UI components
│       ├── stores/         # Pinia stores (auth, chat)
│       ├── router/         # Vue Router with auth guard
│       └── styles/         # Global CSS and variables
├── docker-compose.yml      # PostgreSQL + Redis
└── .env.example            # Environment template
```

## Ports

| Service | Port |
|---------|------|
| Frontend (dev) | `3000` |
| Backend API | `8001` |
| PostgreSQL | `15432` |
| Redis | `16379` |

## License

MIT
