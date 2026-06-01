"""System tools — built-in tools executed locally (no MCP overhead)."""
from typing import Any

_SYSTEM_TOOL_SCHEMAS = [
    {"type": "function", "function": {"name": "rag_retrieve", "description": "从企业知识库检索文档信息。参数：question(检索问题)、kb_id(知识库ID，可选)、doc_ids(文档ID列表，可选)、top_k(返回数量，默认5)", "parameters": {"type": "object", "properties": {"question": {"type": "string", "description": "检索问题，使用关键短语"}, "kb_id": {"type": "string", "description": "知识库ID（可选）"}, "doc_ids": {"type": "array", "items": {"type": "string"}, "description": "文档ID列表（可选）"}, "top_k": {"type": "integer", "default": 5, "description": "返回结果数量"}}, "required": ["question"]}}},
    {"type": "function", "function": {"name": "web_search", "description": "网络搜索。参数：query(搜索查询)、max_results(最大结果数，默认5)", "parameters": {"type": "object", "properties": {"query": {"type": "string", "description": "搜索查询"}, "max_results": {"type": "integer", "default": 5}, "top_k": {"type": "integer", "description": "返回给LLM的结果数（可选）"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "crawl_url", "description": "抓取网页内容并存入知识库。参数：url(网页地址)、kb_id(目标知识库ID，可选)", "parameters": {"type": "object", "properties": {"url": {"type": "string", "description": "要抓取的网页地址"}, "kb_id": {"type": "string", "description": "目标知识库ID（可选，不指定则使用默认）"}}, "required": ["url"]}}},
]

_SYSTEM_TOOL_NAMES = {"rag_retrieve", "web_search", "crawl_url"}

class SystemToolBackend:
    """内置工具后端 — 直接本地函数调用，不走 MCP 子进程。"""
    def supports(self, tool_name: str) -> bool:
        return tool_name in _SYSTEM_TOOL_NAMES
    async def get_tool_schemas(self) -> list[dict[str, Any]]:
        return _SYSTEM_TOOL_SCHEMAS
    async def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "rag_retrieve": result = await _rag_retrieve(**args)
        elif tool_name == "web_search": result = await _web_search(**args)
        elif tool_name == "crawl_url": result = await _crawl_url(**args)
        else: return {"status": "error", "result": f"Unknown system tool: {tool_name}", "isError": True}
        return {"status": "success", "result": result, "isError": False}

async def _rag_retrieve(question: str = None, query: str = None, kb_id: str = None, doc_ids: list = None, top_k: int = 5) -> dict[str, Any]:
    from core.database import AsyncSessionLocal
    from knowledge.retrieval import RetrievalService
    from core.logging import log as _log
    question = question or query
    _log.info(f"[rag_retrieve] start: question={question}")
    try:
        async with AsyncSessionLocal() as db:
            if not kb_id: kb_id = await _get_or_create_default_kb(db)
            kb_ids = [kb_id]
            retrieval_service = RetrievalService()
            references = await retrieval_service.retrieve(db=db, question=question, kb_ids=kb_ids, doc_ids=doc_ids, top_k=top_k)
            if not references: return {"references": [], "reference_count": 0, "message": "根据现有知识库，未找到与您问题相关的信息。"}
            return {"references": [ref.model_dump() for ref in references], "reference_count": len(references)}
    except ValueError as e: return {"references": [], "reference_count": 0, "message": f"知识库暂无可用内容：{str(e)}"}
    except Exception as e: return {"references": [], "reference_count": 0, "message": f"检索过程中出现错误：{str(e)}"}

async def _web_search(query: str, max_results: int = 5, top_k: int = None) -> dict[str, Any]:
    from core.config import get_settings
    from core.logging import log as _log
    if top_k is not None: max_results = top_k
    settings = get_settings()
    if not settings.tavily_api_key: return {"success": False, "results": [], "message": "未配置 Tavily API Key"}
    try:
        from tavily import TavilyClient
        _log.info(f"[web_search] Tavily 搜索: {query}")
        client = TavilyClient(api_key=settings.tavily_api_key)
        response = client.search(query=query, search_depth="basic", max_results=max_results, include_answer=False)
        results = response.get("results", [])
        if not results: return {"success": False, "results": [], "message": "未找到相关搜索结果"}
        formatted = [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")} for r in results]
        return {"success": True, "results": formatted, "message": f"找到 {len(formatted)} 条搜索结果"}
    except Exception as e:
        _log.error(f"[web_search] 失败: {e}")
        return {"success": False, "results": [], "message": f"搜索过程中出现错误：{str(e)}"}

async def _crawl_url(url: str, kb_id: str = None) -> dict[str, Any]:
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
        if not url.startswith(("http://", "https://")): return {"success": False, "message": "URL 必须以 http:// 或 https:// 开头"}
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            response = await client.get(url); response.raise_for_status()
            html_content = response.text
        soup = BeautifulSoup(html_content, "html.parser")
        for tag in soup.find_all(["script", "style", "nav", "footer", "aside", "header", "form", "iframe", "noscript"]): tag.decompose()
        title_tag = soup.find("title"); title = title_tag.get_text().strip() if title_tag else ""
        body = soup.find("body"); content = body.get_text(separator="\n", strip=True) if body else ""
        content = "\n".join(line.strip() for line in content.split("\n") if line.strip())
        if not content or len(content) < 50:
            import trafilatura
            extracted = trafilatura.extract(html_content, url=url, include_comments=False)
            if extracted: content = extracted
        if content and len(content) >= 50: content = await _structure_content_with_llm(content, title=title or url)
        if not content or len(content) < 50: return {"success": False, "message": "无法从该页面提取有效内容"}
        chunks = _semantic_chunk(content, max_chunk_size=600)
        if not chunks: chunks = [c.strip() for c in content.split('\n') if len(c.strip()) >= 40]
        if not chunks: chunks = [content[:800]]
        async with AsyncSessionLocal() as db:
            embedding_service = EmbeddingService()
            if not kb_id: kb_id = await _get_or_create_default_kb(db)
            vectors = await embedding_service.embed_dense(chunks)
            doc_id = str(uuid.uuid4()); chunk_ids = [str(uuid.uuid4()) for _ in range(len(chunks))]
            settings = get_settings(); upload_dir = settings.upload_dir; os.makedirs(upload_dir, exist_ok=True)
            safe_name = "".join(c for c in (title or url) if c.isalnum() or c in (' ', '-', '_')).rstrip()
            safe_name = safe_name.replace(' ', '_')[:80] or "webpage"
            stored_filename = f"{safe_name}_{doc_id[:8]}.txt"; file_path = os.path.join(upload_dir, stored_filename)
            full_content = "\n\n".join(chunks)
            with open(file_path, "w", encoding="utf-8") as f: f.write(full_content)
            doc = Document(id=doc_id, kb_id=kb_id, filename=stored_filename, original_filename=title or url, file_path=file_path, file_size=len(full_content.encode("utf-8")), file_type="txt", mime_type="text/plain", status="completed", chunk_count=len(chunks), processed_at=datetime.now(timezone.utc))
            db.add(doc)
            for i, chunk_text in enumerate(chunks):
                content_hash = hashlib.sha256(chunk_text.encode("utf-8")).hexdigest()
                jieba_tokens = embedding_service.tokenize_for_tsvector(chunk_text)
                chunk_doc = DocumentChunk(id=chunk_ids[i], document_id=doc_id, kb_id=kb_id, content=chunk_text, content_hash=content_hash, embedding=vectors[i], tsvector_content=jieba_tokens, chunk_index=i)
                db.add(chunk_doc)
            kb = await db.get(KnowledgeBase, kb_id)
            if kb: kb.document_count = (kb.document_count or 0) + 1; kb.total_chunks = (kb.total_chunks or 0) + len(chunks)
            await db.commit()
            _log.info(f"[crawl_url] 成功: url={url}, doc_id={doc_id}")
            return {"success": True, "url": url, "title": title, "doc_id": doc_id, "chunks": len(chunks), "message": f"成功抓取并存入知识库，获得 {len(chunks)} 个内容块"}
    except httpx.HTTPError as e:
        _log.error(f"[crawl_url] HTTP 错误: {url}, {e}"); return {"success": False, "message": f"抓取失败：{str(e)}"}
    except Exception as e:
        _log.error(f"[crawl_url] 错误: {url}, {e}"); return {"success": False, "message": f"处理失败：{str(e)}"}

async def _get_or_create_default_kb(db) -> str:
    from models import KnowledgeBase, User
    from sqlalchemy import select
    import uuid
    from core.logging import log as _log
    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.status == "active"))
    kbs = result.scalars().all()
    if kbs: return kbs[0].id
    result = await db.execute(select(User).limit(1))
    user = result.scalar_one_or_none()
    if not user: raise ValueError("系统中没有用户，无法创建默认知识库")
    kb = KnowledgeBase(id=str(uuid.uuid4()), name="默认知识库", description="系统自动创建的默认知识库", owner_id=user.id, status="active", is_public=True)
    db.add(kb); await db.commit(); await db.refresh(kb)
    _log.info(f"[KB] 自动创建默认知识库: {kb.id}")
    return kb.id

async def _structure_content_with_llm(raw_text: str, title: str = "") -> str:
    from llm.service import LLMService
    from core.logging import log as _log
    prompt = f"将以下网页原始文本整理成结构清晰的 Markdown。\n\n要求：\n1. 删除导航栏、广告、版权声明、页脚、无关推荐等噪音内容\n2. 保留正文中的关键信息，用 Markdown 列表或表格清晰呈现\n3. 用 ## 小标题对内容分段，标题简洁明确\n4. 只输出整理后的 Markdown 内容，不要任何解释、总结或额外说明\n\n原始网页标题：{title or '无'}\n\n原始文本：\n{raw_text[:10000]}"
    try:
        llm = LLMService()
        response = await llm.chat_completion(messages=[{"role": "user", "content": prompt}], temperature=0.2, max_tokens=4000)
        structured = response.get("content", "").strip()
        if structured and len(structured) >= 100: return structured
    except Exception as e: _log.warning(f"[crawl_url] LLM 结构化失败: {e}")
    return raw_text

def _semantic_chunk(text: str, max_chunk_size: int = 600) -> list[str]:
    import re
    sections = re.split(r'\n(?=## )', text)
    chunks: list[str] = []
    for sec in sections:
        sec = sec.strip()
        if not sec: continue
        if len(sec) <= max_chunk_size: chunks.append(sec)
        else:
            paragraphs = sec.split('\n'); current: list[str] = []; current_len = 0
            for p in paragraphs:
                p_len = len(p) + 1
                if current_len + p_len > max_chunk_size and current:
                    chunks.append('\n'.join(current))
                    current = [current[0]] if current[0].startswith('## ') else []
                    current_len = sum(len(x) + 1 for x in current)
                current.append(p); current_len += p_len
            if current:
                chunk = '\n'.join(current).strip()
                if chunk: chunks.append(chunk)
    return [c for c in chunks if len(c) >= 40]
