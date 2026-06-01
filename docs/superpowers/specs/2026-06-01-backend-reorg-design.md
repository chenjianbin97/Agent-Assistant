# Backend 文件重组设计文档

**日期:** 2026-06-01
**状态:** Draft

## 1. 概述

按功能模块重组后端目录结构：删除死代码，合并 `mcp_server/` 到 `system_tool_backend`，将 `services/` 子模块提升为顶层模块，`core/` 保持为基础设施层。

## 2. 目标结构

```
backend/
├── main.py                         # 入口（不变）
│
├── api/                            # 路由层
│   └── v1/
│       ├── __init__.py             # 路由注册
│       ├── auth.py                 # POST /auth/login, /auth/register, /auth/logout, GET /auth/me
│       ├── chat.py                 # POST /rag/query/stream-events（从 rag.py 重命名）
│       ├── conversation.py         # CRUD /conversations
│       ├── document.py             # CRUD /documents
│       ├── image.py                # POST /images/upload
│       ├── knowledge_base.py       # CRUD /knowledge-bases
│       ├── web_page.py             # CRUD /web_pages
│       └── admin.py                # GET /admin/*
│
├── agent/                          # Agent 运行时（原 services/agent/）
│   ├── __init__.py
│   ├── runtime.py                  # AgentRuntime — ReAct 循环
│   ├── session.py                  # AgentSession — JSONL 对话历史
│   ├── orchestrator.py             # ChatOrchestrator — 入口
│   ├── conversation_manager.py     # ConversationManager — 会话路由
│   ├── permission_policy.py        # PermissionPolicy — 工具权限
│   └── hooks.py                    # Hook 系统
│
├── tools/                          # 工具系统（合并 mcp_server/ + services/mcp/ + services/agent/tool*.py + services/tools/）
│   ├── __init__.py
│   ├── executor.py                 # ToolExecutor + ToolBackend 协议（原 tool_executor.py）
│   ├── system_backend.py           # 内置工具实现 + schema（合并 game_server.py → system_tool_backend.py）
│   ├── mcp_backend.py              # MCP 工具代理（原 mcp_tool_backend.py）
│   ├── mcp_manager.py              # MCP 连接管理（原 services/mcp/mcp_manager.py）
│   ├── mcp_config.py               # MCP 配置加载（原 services/mcp/mcp_server_config.py）
│   ├── prompts.py                  # PromptService（原 services/tools/prompt_service.py）
│   └── web_page.py                 # WebPageService（原 services/tools/web_page_service.py）
│
├── llm/                            # LLM 层（原 services/llm/）
│   ├── __init__.py
│   ├── service.py                  # LLMService 门面（原 llm_service.py）
│   ├── chain.py                    # ChainRunner 模型链
│   ├── embedding.py                # EmbeddingService（原 embedding_service.py）
│   ├── rerank.py                   # RerankService（原 rerank_service.py）
│   └── providers/
│       ├── __init__.py             # build_chain, build_providers
│       ├── base.py                 # BaseLLMProvider
│       ├── openai_compat.py        # OpenAICompatProvider
│       ├── anthropic.py            # AnthropicProvider
│       ├── deepseek.py             # DeepSeekProvider
│       └── minimax.py              # MiniMaxProvider
│
├── knowledge/                      # 知识管理（原 services/knowledge/ + services/conversation/rag_service.py + core/document_tasks.py）
│   ├── __init__.py
│   ├── retrieval.py                # RetrievalService（原 rag_service.py）
│   ├── kb_service.py               # KnowledgeBaseService
│   ├── document_service.py         # DocumentService
│   └── document_tasks.py           # arq 后台文档处理（原 core/document_tasks.py）
│
├── conversation/                   # 会话 DB 管理（原 services/conversation/ 去 rag_service 和 buffer）
│   ├── __init__.py
│   ├── service.py                  # ConversationService（原 conversation_service.py）
│   └── message.py                  # ConversationMessage
│
├── auth/                           # 认证（原 services/user/）
│   ├── __init__.py
│   ├── service.py                  # AuthService（原 auth_service.py）
│   └── user_service.py             # UserService
│
├── core/                           # 基础设施
│   ├── __init__.py
│   ├── config.py
│   ├── database.py
│   ├── logging.py
│   ├── tracing.py
│   ├── exceptions.py
│   ├── job_queue.py                # arq 连接池
│   └── worker.py                   # arq WorkerSettings
│
├── models/                         # ORM 模型（不变）
├── schemas/                        # Pydantic 模型（不变）
├── prompts/                        # LLM 模板文件（不变）
├── migrations/                     # SQL 迁移（不变）
└── tests/                          # 测试（import 路径同步更新）
```

## 3. 删除清单

| 路径 | 原因 |
|------|------|
| `mcp_server/` | 合并进 `tools/system_backend.py` |
| `services/agent/planner.py` | 死代码，无外部引用 |
| `services/conversation/buffer_service.py` | 死代码，无外部引用 |
| `services/tools/trace_service.py` | 死代码，无外部引用 |

## 4. 重命名清单

| 旧路径 | 新路径 |
|--------|--------|
| `services/agent/runtime.py` | `agent/runtime.py` |
| `services/agent/session.py` | `agent/session.py` |
| `services/agent/orchestrator.py` | `agent/orchestrator.py` |
| `services/agent/conversation_manager.py` | `agent/conversation_manager.py` |
| `services/agent/permission_policy.py` | `agent/permission_policy.py` |
| `services/agent/hooks.py` | `agent/hooks.py` |
| `services/agent/tool_executor.py` | `tools/executor.py` |
| `services/agent/system_tool_backend.py` | `tools/system_backend.py` |
| `services/agent/mcp_tool_backend.py` | `tools/mcp_backend.py` |
| `services/mcp/mcp_manager.py` | `tools/mcp_manager.py` |
| `services/mcp/mcp_server_config.py` | `tools/mcp_config.py` |
| `services/tools/prompt_service.py` | `tools/prompts.py` |
| `services/tools/web_page_service.py` | `tools/web_page.py` |
| `services/llm/llm_service.py` | `llm/service.py` |
| `services/llm/embedding_service.py` | `llm/embedding.py` |
| `services/llm/rerank_service.py` | `llm/rerank.py` |
| `services/conversation/rag_service.py` | `knowledge/retrieval.py` |
| `services/conversation/conversation_service.py` | `conversation/service.py` |
| `services/knowledge/knowledge_base_service.py` | `knowledge/kb_service.py` |
| `services/knowledge/document_service.py` | `knowledge/document_service.py` |
| `services/user/auth_service.py` | `auth/service.py` |
| `services/user/user_service.py` | `auth/user_service.py` |
| `core/document_tasks.py` | `knowledge/document_tasks.py` |
| `api/v1/rag.py` | `api/v1/chat.py` |

## 5. mcp_server 合并细节

`mcp_server/game_server.py` 中的三个工具函数和三个辅助函数全部搬入 `tools/system_backend.py`：

- `rag_retrieve()` — 去掉 `@mcp.tool()` 装饰器
- `web_search()` — 去掉 `@mcp.tool()` 装饰器
- `crawl_url()` — 去掉 `@mcp.tool()` 装饰器
- `_get_or_create_default_kb()` — 内部辅助
- `_structure_content_with_llm()` — 内部辅助
- `_semantic_chunk()` — 内部辅助

`SystemToolBackend.execute()` 不再 import `mcp_server`，直接调用同文件内的函数。

`mcp_servers.json` 清空 `servers` 字段为 `{}`。

## 6. import 更新范围

约 40 个文件需要更新 import 路径。核心规则：

- `from services.agent.xxx import` → `from agent.xxx import`
- `from services.llm.xxx import` → `from llm.xxx import`
- `from services.knowledge.xxx import` → `from knowledge.xxx import`
- `from services.conversation.xxx import` → `from conversation.xxx import`
- `from services.user.xxx import` → `from auth.xxx import`
- `from services.mcp.xxx import` → `from tools.xxx import`
- `from services.tools.xxx import` → `from tools.xxx import`
- `from core.document_tasks import` → `from knowledge.document_tasks import`
- `from mcp_server.xxx import` → `from tools.system_backend import`

## 7. 兼容性

- API 路由接口不变
- `main.py` 的 `app.include_router` 路径更新
- `core/worker.py` 的 `process_document_task` import 路径更新
- 所有测试文件的 import 同步更新
