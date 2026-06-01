# Backend Directory Reorganization Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorganize backend into flat functional modules (agent/, tools/, llm/, knowledge/, conversation/, auth/), merge mcp_server/ into system_backend, delete dead code.

**Architecture:** `git mv` files to new locations, then bulk-update all import statements across the codebase, verify tests pass.

**Tech Stack:** Python 3.12, git mv for file moves, sed-like find-replace for imports.

---

## File Structure

```
backend/
├── agent/         ← services/agent/ (minus planner.py, minus tool_*.py)
├── tools/         ← services/mcp/ + services/tools/ + services/agent/tool*.py + mcp_server/ merge
├── llm/           ← services/llm/
├── knowledge/     ← services/knowledge/ + services/conversation/rag_service.py + core/document_tasks.py
├── conversation/  ← services/conversation/ (minus rag_service.py, minus buffer_service.py)
├── auth/          ← services/user/
├── core/          ← core/ (minus document_tasks.py)
├── api/v1/        ← rag.py → chat.py
├── models/        ← unchanged
├── schemas/       ← unchanged
├── prompts/       ← unchanged
├── migrations/    ← unchanged
└── tests/         ← import updates
```

---

### Task 1: Create directories and move agent files

- [ ] **Step 1: Create new directories**

```bash
cd "D:/personal/agents_project/assistant-agent/backend"
mkdir -p agent tools llm knowledge conversation auth
```

- [ ] **Step 2: Move agent files (git mv)**

```bash
cd "D:/personal/agents_project/assistant-agent/backend"
git mv services/agent/runtime.py agent/runtime.py
git mv services/agent/session.py agent/session.py
git mv services/agent/orchestrator.py agent/orchestrator.py
git mv services/agent/conversation_manager.py agent/conversation_manager.py
git mv services/agent/permission_policy.py agent/permission_policy.py
git mv services/agent/hooks.py agent/hooks.py
```

- [ ] **Step 3: Commit**

```bash
cd "D:/personal/agents_project/assistant-agent"
git add -A
git commit -m "refactor: move agent files to backend/agent/"
```

---

### Task 2: Move tools files

- [ ] **Step 1: Move tools-related files**

```bash
cd "D:/personal/agents_project/assistant-agent/backend"
git mv services/agent/tool_executor.py tools/executor.py
git mv services/agent/system_tool_backend.py tools/system_backend.py
git mv services/agent/mcp_tool_backend.py tools/mcp_backend.py
git mv services/mcp/mcp_manager.py tools/mcp_manager.py
git mv services/mcp/mcp_server_config.py tools/mcp_config.py
git mv services/tools/prompt_service.py tools/prompts.py
git mv services/tools/web_page_service.py tools/web_page.py
```

- [ ] **Step 2: Commit**

```bash
cd "D:/personal/agents_project/assistant-agent"
git add -A
git commit -m "refactor: move tools files to backend/tools/"
```

---

### Task 3: Move llm, knowledge, conversation, auth files

- [ ] **Step 1: Move llm files**

```bash
cd "D:/personal/agents_project/assistant-agent/backend"
git mv services/llm/llm_service.py llm/service.py
git mv services/llm/chain.py llm/chain.py
git mv services/llm/embedding_service.py llm/embedding.py
git mv services/llm/rerank_service.py llm/rerank.py
git mv services/llm/providers llm/providers
```

- [ ] **Step 2: Move knowledge files**

```bash
git mv services/knowledge/knowledge_base_service.py knowledge/kb_service.py
git mv services/knowledge/document_service.py knowledge/document_service.py
git mv services/conversation/rag_service.py knowledge/retrieval.py
git mv core/document_tasks.py knowledge/document_tasks.py
```

- [ ] **Step 3: Move conversation files**

```bash
git mv services/conversation/conversation_service.py conversation/service.py
git mv services/conversation/message.py conversation/message.py
```

- [ ] **Step 4: Move auth files**

```bash
git mv services/user/auth_service.py auth/service.py
git mv services/user/user_service.py auth/user_service.py
```

- [ ] **Step 5: Commit**

```bash
cd "D:/personal/agents_project/assistant-agent"
git add -A
git commit -m "refactor: move llm/knowledge/conversation/auth to top-level modules"
```

---

### Task 4: Merge mcp_server into tools/system_backend.py

- [ ] **Step 1: Read current files**

Read `mcp_server/game_server.py` and `tools/system_backend.py` to understand current content.

- [ ] **Step 2: Write merged system_backend.py**

Replace `tools/system_backend.py` with all functions from `game_server.py` (without `@mcp.tool()` decorators) plus the existing `SystemToolBackend` class. The `SystemToolBackend.execute()` method calls local functions directly instead of importing from `mcp_server`.

Final `tools/system_backend.py`:

```python
"""System tools — built-in tools executed locally (no MCP overhead)."""
from typing import Any

# ═══════════════════════════════════════════════════════════════
# Tool schemas
# ═══════════════════════════════════════════════════════════════

_SYSTEM_TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "rag_retrieve",
            "description": "从企业知识库检索文档信息。参数：question(检索问题)、kb_id(知识库ID，可选)、doc_ids(文档ID列表，可选)、top_k(返回数量，默认5)",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "检索问题，使用关键短语"},
                    "kb_id": {"type": "string", "description": "知识库ID（可选）"},
                    "doc_ids": {"type": "array", "items": {"type": "string"}, "description": "文档ID列表（可选）"},
                    "top_k": {"type": "integer", "default": 5, "description": "返回结果数量"},
                },
                "required": ["question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "网络搜索。参数：query(搜索查询)、max_results(最大结果数，默认5)",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索查询"},
                    "max_results": {"type": "integer", "default": 5},
                    "top_k": {"type": "integer", "description": "返回给LLM的结果数（可选）"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "crawl_url",
            "description": "抓取网页内容并存入知识库。参数：url(网页地址)、kb_id(目标知识库ID，可选)",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "要抓取的网页地址"},
                    "kb_id": {"type": "string", "description": "目标知识库ID（可选，不指定则使用默认）"},
                },
                "required": ["url"],
            },
        },
    },
]

_SYSTEM_TOOL_NAMES = {"rag_retrieve", "web_search", "crawl_url"}

# ═══════════════════════════════════════════════════════════════
# ToolExecutor backend
# ═══════════════════════════════════════════════════════════════

class SystemToolBackend:
    """内置工具后端 — 直接本地函数调用，不走 MCP 子进程。"""

    def supports(self, tool_name: str) -> bool:
        return tool_name in _SYSTEM_TOOL_NAMES

    async def get_tool_schemas(self) -> list[dict[str, Any]]:
        return _SYSTEM_TOOL_SCHEMAS

    async def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "rag_retrieve":
            result = await _rag_retrieve(**args)
        elif tool_name == "web_search":
            result = await _web_search(**args)
        elif tool_name == "crawl_url":
            result = await _crawl_url(**args)
        else:
            return {"status": "error", "result": f"Unknown system tool: {tool_name}", "isError": True}
        return {"status": "success", "result": result, "isError": False}


# ═══════════════════════════════════════════════════════════════
# Tool implementations (migrated from mcp_server/game_server.py)
# ═══════════════════════════════════════════════════════════════

async def _rag_retrieve(
    question: str = None,
    query: str = None,
    kb_id: str = None,
    doc_ids: list = None,
    top_k: int = 5,
) -> dict[str, Any]:
    """从企业知识库检索文档信息。"""
    from core.database import AsyncSessionLocal
    from knowledge.retrieval import RetrievalService
    from core.logging import log as _log

    question = question or query
    _log.info(f"[rag_retrieve] start: question={question}, doc_ids={doc_ids}")
    try:
        async with AsyncSessionLocal() as db:
            if not kb_id:
                kb_id = await _get_or_create_default_kb(db)
            kb_ids = [kb_id]
            retrieval_service = RetrievalService()
            references = await retrieval_service.retrieve(
                db=db, question=question, kb_ids=kb_ids,
                doc_ids=doc_ids, top_k=top_k,
            )
            if not references:
                return {
                    "references": [], "reference_count": 0,
                    "message": "根据现有知识库，未找到与您问题相关的信息。",
                }
            return {
                "references": [ref.model_dump() for ref in references],
                "reference_count": len(references),
            }
    except ValueError as e:
        return {"references": [], "reference_count": 0, "message": f"知识库暂无可用内容：{str(e)}"}
    except Exception as e:
        return {"references": [], "reference_count": 0, "message": f"检索过程中出现错误：{str(e)}"}


async def _web_search(query: str, max_results: int = 5, top_k: int = None) -> dict[str, Any]:
    """网页搜索工具。"""
    from core.config import get_settings
    from core.logging import log as _log

    if top_k is not None:
        max_results = top_k

    settings = get_settings()
    if not settings.tavily_api_key:
        return {"success": False, "results": [], "message": "未配置 Tavily API Key"}

    try:
        from tavily import TavilyClient
        _log.info(f"[web_search] Tavily 搜索: {query}, max_results={max_results}")
        client = TavilyClient(api_key=settings.tavily_api_key)
        response = client.search(query=query, search_depth="basic", max_results=max_results, include_answer=False)
        results = response.get("results", [])
        if not results:
            return {"success": False, "results": [], "message": "未找到相关搜索结果"}
        formatted = [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")} for r in results]
        return {"success": True, "results": formatted, "message": f"找到 {len(formatted)} 条搜索结果"}
    except Exception as e:
        _log.error(f"[web_search] Tavily 搜索失败: {e}")
        return {"success": False, "results": [], "message": f"搜索过程中出现错误：{str(e)}"}


async def _crawl_url(url: str, kb_id: str = None) -> dict[str, Any]:
    """从网页抓取内容并存入知识库。"""
    import os, hashlib, uuid
    from datetime import datetime, timezone
    import httpx
    from bs4 import BeautifulSoup
    from core.database import AsyncSessionLocal
    from core.logging import log as _log
    from llm.embedding import EmbeddingService
    from models import Document, DocumentChunk, KnowledgeBase
    from core.config import get_settings

    _log.info(f"[crawl_url] 开始抓取: {url}")

    try:
        if not url.startswith(("http://", "https://")):
            return {"success": False, "message": "URL 必须以 http:// 或 https:// 开头"}

        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            response = await client.get(url)
            response.raise_for_status()
            html_content = response.text

        soup = BeautifulSoup(html_content, "html.parser")
        for tag in soup.find_all(["script", "style", "nav", "footer", "aside", "header", "form", "iframe", "noscript"]):
            tag.decompose()

        title_tag = soup.find("title")
        title = title_tag.get_text().strip() if title_tag else ""
        body = soup.find("body")
        content = body.get_text(separator="\n", strip=True) if body else ""
        content = "\n".join(line.strip() for line in content.split("\n") if line.strip())

        if not content or len(content) < 50:
            import trafilatura
            extracted = trafilatura.extract(html_content, url=url, include_comments=False)
            if extracted:
                content = extracted

        if content and len(content) >= 50:
            content = await _structure_content_with_llm(content, title=title or url)

        if not content or len(content) < 50:
            return {"success": False, "message": "无法从该页面提取有效内容"}

        chunks = _semantic_chunk(content, max_chunk_size=600)
        if not chunks:
            chunks = [c.strip() for c in content.split('\n') if len(c.strip()) >= 40]
        if not chunks:
            chunks = [content[:800]]

        async with AsyncSessionLocal() as db:
            embedding_service = EmbeddingService()
            if not kb_id:
                kb_id = await _get_or_create_default_kb(db)
            vectors = await embedding_service.embed_dense(chunks)

            doc_id = str(uuid.uuid4())
            chunk_ids = [str(uuid.uuid4()) for _ in range(len(chunks))]

            settings = get_settings()
            upload_dir = settings.upload_dir
            os.makedirs(upload_dir, exist_ok=True)

            safe_name = "".join(c for c in (title or url) if c.isalnum() or c in (' ', '-', '_')).rstrip()
            safe_name = safe_name.replace(' ', '_')[:80] or "webpage"
            stored_filename = f"{safe_name}_{doc_id[:8]}.txt"
            file_path = os.path.join(upload_dir, stored_filename)

            full_content = "\n\n".join(chunks)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(full_content)

            doc = Document(
                id=doc_id, kb_id=kb_id, filename=stored_filename,
                original_filename=title or url, file_path=file_path,
                file_size=len(full_content.encode("utf-8")), file_type="txt",
                mime_type="text/plain", status="completed",
                chunk_count=len(chunks), processed_at=datetime.now(timezone.utc),
            )
            db.add(doc)

            for i, chunk_text in enumerate(chunks):
                content_hash = hashlib.sha256(chunk_text.encode("utf-8")).hexdigest()
                jieba_tokens = embedding_service.tokenize_for_tsvector(chunk_text)
                chunk_doc = DocumentChunk(
                    id=chunk_ids[i], document_id=doc_id, kb_id=kb_id,
                    content=chunk_text, content_hash=content_hash,
                    embedding=vectors[i], tsvector_content=jieba_tokens, chunk_index=i,
                )
                db.add(chunk_doc)

            kb = await db.get(KnowledgeBase, kb_id)
            if kb:
                kb.document_count = (kb.document_count or 0) + 1
                kb.total_chunks = (kb.total_chunks or 0) + len(chunks)

            await db.commit()
            _log.info(f"[crawl_url] 成功: url={url}, chunks={len(chunks)}, doc_id={doc_id}")
            return {"success": True, "url": url, "title": title, "doc_id": doc_id, "chunks": len(chunks), "message": f"成功抓取并存入知识库，获得 {len(chunks)} 个内容块"}

    except httpx.HTTPError as e:
        _log.error(f"[crawl_url] HTTP 错误: {url}, {e}")
        return {"success": False, "message": f"抓取失败：{str(e)}"}
    except Exception as e:
        _log.error(f"[crawl_url] 错误: {url}, {e}")
        return {"success": False, "message": f"处理失败：{str(e)}"}


# ═══════════════════════════════════════════════════════════════
# Internal helpers
# ═══════════════════════════════════════════════════════════════

async def _get_or_create_default_kb(db) -> str:
    """获取默认知识库 ID，如果没有则自动创建。"""
    from models import KnowledgeBase, User
    from sqlalchemy import select
    import uuid
    from core.logging import log as _log

    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.status == "active"))
    kbs = result.scalars().all()
    if kbs:
        return kbs[0].id

    result = await db.execute(select(User).limit(1))
    user = result.scalar_one_or_none()
    if not user:
        raise ValueError("系统中没有用户，无法创建默认知识库")

    kb = KnowledgeBase(
        id=str(uuid.uuid4()), name="默认知识库",
        description="系统自动创建的默认知识库",
        owner_id=user.id, status="active", is_public=True,
    )
    db.add(kb)
    await db.commit()
    await db.refresh(kb)
    _log.info(f"[KB] 自动创建默认知识库: {kb.id}")
    return kb.id


async def _structure_content_with_llm(raw_text: str, title: str = "") -> str:
    """使用 LLM 将杂乱网页文本整理成结构化 Markdown。"""
    from llm.service import LLMService
    from core.logging import log as _log

    prompt = f"""将以下网页原始文本整理成结构清晰的 Markdown。

要求：
1. 删除导航栏、广告、版权声明、页脚、无关推荐等噪音内容
2. 保留正文中的关键信息，用 Markdown 列表或表格清晰呈现
3. 用 ## 小标题对内容分段，标题简洁明确
4. 只输出整理后的 Markdown 内容，不要任何解释、总结或额外说明

原始网页标题：{title or "无"}

原始文本：
{raw_text[:10000]}
"""
    try:
        llm = LLMService()
        response = await llm.chat_completion(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2, max_tokens=4000,
        )
        structured = response.get("content", "").strip()
        if structured and len(structured) >= 100:
            return structured
    except Exception as e:
        _log.warning(f"[crawl_url] LLM 结构化失败，回退到原始文本: {e}")
    return raw_text


def _semantic_chunk(text: str, max_chunk_size: int = 600) -> list[str]:
    """按 Markdown 标题语义分块。"""
    import re

    sections = re.split(r'\n(?=## )', text)
    chunks: list[str] = []
    for sec in sections:
        sec = sec.strip()
        if not sec:
            continue
        if len(sec) <= max_chunk_size:
            chunks.append(sec)
        else:
            paragraphs = sec.split('\n')
            current: list[str] = []
            current_len = 0
            for p in paragraphs:
                p_len = len(p) + 1
                if current_len + p_len > max_chunk_size and current:
                    chunks.append('\n'.join(current))
                    current = [current[0]] if current[0].startswith('## ') else []
                    current_len = sum(len(x) + 1 for x in current)
                current.append(p)
                current_len += p_len
            if current:
                chunk = '\n'.join(current).strip()
                if chunk:
                    chunks.append(chunk)
    return [c for c in chunks if len(c) >= 40]
```

- [ ] **Step 2: Delete mcp_server directory and update mcp_servers.json**

```bash
cd "D:/personal/agents_project/assistant-agent/backend"
git rm -r mcp_server/
```

Update `mcp_servers.json` to:
```json
{"servers": {}}
```

- [ ] **Step 3: Commit**

```bash
cd "D:/personal/agents_project/assistant-agent"
git add -A
git commit -m "refactor: merge mcp_server into tools/system_backend.py, remove MCP wrapper"
```

---

### Task 5: Bulk update all imports

Run these find-replace commands from the backend directory. Use `sed` or Python to replace old import paths with new ones across all `.py` files.

- [ ] **Step 1: Run import replacements**

```bash
cd "D:/personal/agents_project/assistant-agent/backend"

# agent: services.agent.* → agent.*
find . -name '*.py' -exec sed -i 's/from services\.agent\.runtime/from agent.runtime/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.agent\.session/from agent.session/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.agent\.orchestrator/from agent.orchestrator/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.agent\.conversation_manager/from agent.conversation_manager/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.agent\.permission_policy/from agent.permission_policy/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.agent\.hooks/from agent.hooks/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.agent\.executor/from agent.executor/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.agent import/from agent import/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.agent\./from agent./g' {} +

# tools: services.tools.* / services.mcp.* / services.agent.tool* → tools.*
find . -name '*.py' -exec sed -i 's/from services\.tools\.prompt_service/from tools.prompts/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.tools\.web_page_service/from tools.web_page/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.tools\.trace_service/from tools.trace_service/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.tools import/from tools import/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.tools\./from tools./g' {} +
find . -name '*.py' -exec sed -i 's/from services\.mcp\.mcp_manager/from tools.mcp_manager/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.mcp\.mcp_server_config/from tools.mcp_config/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.mcp import/from tools import/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.mcp\./from tools./g' {} +
find . -name '*.py' -exec sed -i 's/from services\.agent\.tool_executor/from tools.executor/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.agent\.system_tool_backend/from tools.system_backend/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.agent\.mcp_tool_backend/from tools.mcp_backend/g' {} +

# llm: services.llm.* → llm.*
find . -name '*.py' -exec sed -i 's/from services\.llm\.llm_service/from llm.service/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.llm\.embedding_service/from llm.embedding/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.llm\.rerank_service/from llm.rerank/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.llm\.chain/from llm.chain/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.llm\.providers/from llm.providers/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.llm import/from llm import/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.llm\./from llm./g' {} +

# knowledge: services.knowledge.* → knowledge.*
find . -name '*.py' -exec sed -i 's/from services\.knowledge\.knowledge_base_service/from knowledge.kb_service/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.knowledge\.document_service/from knowledge.document_service/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.knowledge import/from knowledge import/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.knowledge\./from knowledge./g' {} +
find . -name '*.py' -exec sed -i 's/from services\.conversation\.rag_service/from knowledge.retrieval/g' {} +

# conversation: services.conversation.* → conversation.*
find . -name '*.py' -exec sed -i 's/from services\.conversation\.conversation_service/from conversation.service/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.conversation\.message/from conversation.message/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.conversation\.buffer_service/from conversation.buffer_service/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.conversation import/from conversation import/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.conversation\./from conversation./g' {} +

# auth: services.user.* → auth.*
find . -name '*.py' -exec sed -i 's/from services\.user\.auth_service/from auth.service/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.user\.user_service/from auth.user_service/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.user import/from auth import/g' {} +
find . -name '*.py' -exec sed -i 's/from services\.user\./from auth./g' {} +

# core: document_tasks moved
find . -name '*.py' -exec sed -i 's/from core\.document_tasks import/from knowledge.document_tasks import/g' {} +
find . -name '*.py' -exec sed -i 's/import core\.document_tasks/import knowledge.document_tasks/g' {} +

# mcp_server → tools.system_backend
find . -name '*.py' -exec sed -i 's/from mcp_server\.game_server import/from tools.system_backend import/g' {} +
find . -name '*.py' -exec sed -i 's/from mcp_server import/from tools.system_backend import/g' {} +

# services umbrella import
find . -name '*.py' -exec sed -i 's/from services import (.*)RetrievalService/from knowledge.retrieval import RetrievalService/g' {} +
```

- [ ] **Step 2: Verify no old paths remain**

```bash
cd "D:/personal/agents_project/assistant-agent/backend"
grep -r "from services\." --include="*.py" . | grep -v ".venv" | grep -v "__pycache__"
grep -r "from mcp_server" --include="*.py" . | grep -v ".venv"
```

These should return empty (no matches).

- [ ] **Step 3: Commit**

```bash
cd "D:/personal/agents_project/assistant-agent"
git add -A
git commit -m "refactor: bulk-update all imports to new module paths"
```

---

### Task 6: Update __init__.py files and clean up

- [ ] **Step 1: Write new __init__.py files**

**`agent/__init__.py`:**
```python
"""Agent runtime."""
from .orchestrator import ChatOrchestrator
from .session import AgentSession
from .runtime import AgentRuntime
from .conversation_manager import ConversationManager
from .permission_policy import PermissionPolicy
from .hooks import default_hooks, HookCallback
```

**`tools/__init__.py`:**
```python
"""Tools system."""
from .executor import ToolExecutor, ToolBackend, ToolNotFoundError
from .system_backend import SystemToolBackend
from .mcp_backend import MCPToolBackend
from .mcp_manager import MCPManager, get_mcp_manager
from .prompts import PromptService
from .web_page import WebPageService
```

**`llm/__init__.py`:**
```python
"""LLM services."""
from .service import LLMService
from .embedding import EmbeddingService
from .rerank import RerankService
from .chain import ChainRunner, ChainStep
from .providers import build_chain
```

**`knowledge/__init__.py`:**
```python
"""Knowledge management."""
from .retrieval import RetrievalService
from .kb_service import KnowledgeBaseService
from .document_service import DocumentService
```

**`conversation/__init__.py`:**
```python
"""Conversation management."""
from .service import ConversationService
from .message import ConversationMessage
```

**`auth/__init__.py`:**
```python
"""Auth services."""
from .service import AuthService
from .user_service import UserService
```

- [ ] **Step 2: Delete old services/ directory**

```bash
cd "D:/personal/agents_project/assistant-agent/backend"
# Remove old services/ tree (only __init__.py and empty dirs left)
rm -rf services/
```

- [ ] **Step 3: Update api/v1/rag.py → api/v1/chat.py**

Rename `api/v1/rag.py` to `api/v1/chat.py` and update `api/v1/__init__.py` router references.

- [ ] **Step 4: Verify main.py still works**

Run: `cd backend && D:\conda\envs\assistant-agent\python.exe -c "from main import app; print('OK')"`
Expected: OK

- [ ] **Step 5: Commit**

```bash
cd "D:/personal/agents_project/assistant-agent"
git add -A
git commit -m "refactor: add module __init__.py files, clean up services/, rename rag→chat"
```

---

### Task 7: Delete dead code

- [ ] **Step 1: Remove dead files**

```bash
cd "D:/personal/agents_project/assistant-agent/backend"
rm -f services/__init__.py 2>/dev/null  # already deleted
# planner.py was not moved (left behind in services/agent/)
# buffer_service.py was not moved (left behind in services/conversation/)
# trace_service.py was not moved (left behind in services/tools/)
```

These files were deliberately NOT moved in Tasks 1-3. They stay in the old `services/` tree which gets deleted.

- [ ] **Step 2: Commit**

```bash
cd "D:/personal/agents_project/assistant-agent"
git add -A
git commit -m "refactor: remove dead code (planner, buffer_service, trace_service)"
```

---

### Task 8: Update tests and verify

- [ ] **Step 1: Fix test imports**

```bash
cd "D:/personal/agents_project/assistant-agent/backend"
# Update remaining services.* references in tests
find tests/ -name '*.py' -exec sed -i 's/from services\.agent\.permission_policy/from agent.permission_policy/g' {} +
find tests/ -name '*.py' -exec sed -i 's/from services\.agent\.hooks/from agent.hooks/g' {} +
find tests/ -name '*.py' -exec sed -i 's/from services\.agent\.runtime/from agent.runtime/g' {} +
find tests/ -name '*.py' -exec sed -i 's/from services\.agent\.conversation_manager/from agent.conversation_manager/g' {} +
find tests/ -name '*.py' -exec sed -i 's/from services\.agent\.tool_executor/from tools.executor/g' {} +
find tests/ -name '*.py' -exec sed -i 's/from services\.agent\.executor/from agent.executor/g' {} +
find tests/ -name '*.py' -exec sed -i 's/from services\.agent import/from agent import/g' {} +
find tests/ -name '*.py' -exec sed -i 's/from services\.agent\./from agent./g' {} +
find tests/ -name '*.py' -exec sed -i 's/from services\.llm\./from llm./g' {} +
find tests/ -name '*.py' -exec sed -i 's/from services\.llm import/from llm import/g' {} +
find tests/ -name '*.py' -exec sed -i 's/from core\.exceptions/from core.exceptions/g' {} +
```

- [ ] **Step 2: Run all unit tests**

```bash
cd "D:/personal/agents_project/assistant-agent/backend"
D:\conda\envs\assistant-agent\python.exe -m pytest tests/ -v --ignore=tests/test_auth.py --ignore=tests/test_knowledge_base.py --ignore=tests/test_rag.py --ignore=tests/test_vector_ops.py
```

Expected: All tests pass (excluding integration tests that need DB).

- [ ] **Step 3: Start server and verify health check**

```bash
D:\conda\envs\assistant-agent\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8001 &
sleep 3
curl http://localhost:8001/health
```

Expected: `{"status":"healthy",...}`

- [ ] **Step 4: Commit**

```bash
cd "D:/personal/agents_project/assistant-agent"
git add -A
git commit -m "refactor: update test imports, verify all tests pass"
```
