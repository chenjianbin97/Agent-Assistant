"""
MCP Server - 信息收集工具
"""
import os
from typing import Dict, Any, List
from fastmcp import FastMCP
from core.logging import log

mcp = FastMCP("信息收集工具")


@mcp.tool()
async def rag_retrieve(
    question: str = None,
    query: str = None,
    kb_id: str = None,
    doc_ids: list = None,
    top_k: int = 5,
) -> Dict[str, Any]:
    """从企业知识库检索公司制度、规范、流程、政策等文档信息。

使用场景：
- 员工询问公司制度（考勤、休假、加班、报销等）
- 员工需要查询流程规范（入职、离职、转正、调岗、审批等）
- 员工咨询OA操作（如何提交请假、如何报销、如何申请物资等）
- 任何需要参考公司文档才能准确回答的问题

参数：
- question: 检索问题，使用员工问题的关键短语（如"年假规定""报销流程""加班申请"）
- top_k: 返回结果数量，默认5条

注意：你必须调用此工具来获取准确的制度信息，不要凭记忆或常识回答。如果工具返回空结果，说明知识库中没有相关文档，请告知员工并建议咨询HR或相关部门。"""
    import asyncio
    from core.database import AsyncSessionLocal
    from services import RetrievalService

    question = question or query
    log.info(f"[rag_retrieve] start: question={question}, doc_ids={doc_ids}")
    try:
        log.info("[rag_retrieve] creating session...")
        async with AsyncSessionLocal() as db:
            log.info("[rag_retrieve] session created")
            if not kb_id:
                log.info("[rag_retrieve] getting default kb...")
                kb_id = await _get_or_create_default_kb(db)
                log.info(f"[rag_retrieve] kb_id={kb_id}")
            kb_ids = [kb_id]
            retrieval_service = RetrievalService()
            log.info("[rag_retrieve] calling retrieve...")
            references = await retrieval_service.retrieve(
                db=db,
                question=question,
                kb_ids=kb_ids,
                doc_ids=doc_ids,
                top_k=top_k,
            )
            log.info(f"[rag_retrieve] retrieved {len(references)} refs")
            if not references:
                return {
                    "references": [],
                    "reference_count": 0,
                    "message": "根据现有知识库，未找到与您问题相关的信息。建议您更改搜索关键词或使用其他方法。",
                }
            return {
                "references": [ref.model_dump() for ref in references],
                "reference_count": len(references),
            }
    except ValueError as e:
        log.info(f"[rag_retrieve] ValueError: {e}")
        return {
            "references": [],
            "reference_count": 0,
            "message": f"知识库暂无可用内容：{str(e)}。请稍尝试其他方法。",
        }
    except Exception as e:
        log.error(f"[rag_retrieve] Exception: {e}")
        return {
            "references": [],
            "reference_count": 0,
            "message": f"检索过程中出现错误：{str(e)}。请尝试其他方法。",
        }


@mcp.tool()
async def web_search(query: str, max_results: int = 5, top_k: int = None) -> Dict[str, Any]:
    """网页搜索工具 - 当知识库中没有相关攻略或资料时使用

    优先使用 rag_retrieve 查知识库，如果知识库没有相关内容，再调用 web_search。
    搜索结果是网页摘要，如果需要某篇文章的完整内容，可以再调用 crawl_url 抓取。

    Args:
        query: 搜索关键词
        max_results: 返回结果数量（默认5条）
    """
    if top_k is not None:
        max_results = top_k

    from core.config import get_settings
    settings = get_settings()

    if not settings.tavily_api_key:
        return {
            "success": False,
            "results": [],
            "message": "未配置 Tavily API Key，无法使用网页搜索。请联系管理员配置 TAVILY_API_KEY。",
        }

    try:
        from tavily import TavilyClient
        log.info(f"[web_search] Tavily 搜索: {query}, max_results={max_results}")
        client = TavilyClient(api_key=settings.tavily_api_key)
        response = client.search(
            query=query,
            search_depth="basic",
            max_results=max_results,
            include_answer=False,
        )
        results = response.get("results", [])
        if not results:
            return {
                "success": False,
                "results": [],
                "message": "未找到相关搜索结果，请尝试更换关键词。",
            }
        formatted = [
            {
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "snippet": r.get("content", ""),
            }
            for r in results
        ]
        return {
            "success": True,
            "results": formatted,
            "message": f"找到 {len(formatted)} 条搜索结果。",
        }
    except Exception as e:
        log.error(f"[web_search] Tavily 搜索失败: {e}")
        return {
            "success": False,
            "results": [],
            "message": f"搜索过程中出现错误：{str(e)}。",
        }


@mcp.tool()
async def crawl_url(url: str, kb_id: str = None) -> Dict[str, Any]:
    """从网页抓取内容并存入知识库

    当用户提供攻略文章URL时使用。

    Args:
        url: 网页 URL
        kb_id: 知识库ID（可选，默认使用第一个活跃知识库）
    """
    from core.database import AsyncSessionLocal
    from services.llm import EmbeddingService
    import hashlib
    import httpx
    from bs4 import BeautifulSoup
    import uuid
    from datetime import datetime, timezone

    log.info(f"[crawl_url] 开始抓取: {url}")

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
                log.info("[crawl_url] BeautifulSoup 内容太少，回退到 trafilatura")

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

            from models import Document, DocumentChunk, KnowledgeBase
            from core.config import get_settings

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
                id=doc_id,
                kb_id=kb_id,
                filename=stored_filename,
                original_filename=title or url,
                file_path=file_path,
                file_size=len(full_content.encode("utf-8")),
                file_type="txt",
                mime_type="text/plain",
                status="completed",
                chunk_count=len(chunks),
                processed_at=datetime.now(timezone.utc),
            )
            db.add(doc)

            for i, chunk_text in enumerate(chunks):
                content_hash = hashlib.sha256(chunk_text.encode("utf-8")).hexdigest()
                jieba_tokens = embedding_service.tokenize_for_tsvector(chunk_text)
                chunk_doc = DocumentChunk(
                    id=chunk_ids[i],
                    document_id=doc_id,
                    kb_id=kb_id,
                    content=chunk_text,
                    content_hash=content_hash,
                    embedding=vectors[i],
                    tsvector_content=jieba_tokens,
                    chunk_index=i,
                )
                db.add(chunk_doc)

            kb = await db.get(KnowledgeBase, kb_id)
            if kb:
                kb.document_count = (kb.document_count or 0) + 1
                kb.total_chunks = (kb.total_chunks or 0) + len(chunks)

            await db.commit()

            log.info(f"[crawl_url] 成功: url={url}, chunks={len(chunks)}, doc_id={doc_id}")
            return {
                "success": True,
                "url": url,
                "title": title,
                "doc_id": doc_id,
                "chunks": len(chunks),
                "message": f"成功抓取并存入知识库，获得 {len(chunks)} 个内容块",
            }

    except httpx.HTTPError as e:
        log.error(f"[crawl_url] HTTP 错误: {url}, {e}")
        return {"success": False, "message": f"抓取失败：{str(e)}"}
    except Exception as e:
        log.error(f"[crawl_url] 错误: {url}, {e}")
        return {"success": False, "message": f"处理失败：{str(e)}"}


# ============== 内部辅助函数 ==============

async def _get_or_create_default_kb(db) -> str:
    """获取默认知识库 ID，如果没有则自动创建"""
    from models import KnowledgeBase, User
    from sqlalchemy import select
    import uuid

    result = await db.execute(
        select(KnowledgeBase).where(KnowledgeBase.status == "active")
    )
    kbs = result.scalars().all()
    if kbs:
        return kbs[0].id

    result = await db.execute(select(User).limit(1))
    user = result.scalar_one_or_none()
    if not user:
        raise ValueError("系统中没有用户，无法创建默认知识库")

    kb = KnowledgeBase(
        id=str(uuid.uuid4()),
        name="默认知识库",
        description="系统自动创建的默认知识库",
        owner_id=user.id,
        status="active",
        is_public=True,
    )
    db.add(kb)
    await db.commit()
    await db.refresh(kb)
    log.info(f"[KB] 自动创建默认知识库: {kb.id}")
    return kb.id


async def _structure_content_with_llm(raw_text: str, title: str = "") -> str:
    """使用 LLM 将杂乱网页文本整理成结构化 Markdown"""
    from services.llm import LLMService

    prompt = f"""将以下网页原始文本整理成结构清晰的 Markdown。

要求：
1. 删除导航栏、广告、版权声明、页脚、无关推荐等噪音内容
2. 保留正文中的关键信息（如武器材料、属性数据、攻略步骤、怪物弱点等），用 Markdown 列表或表格清晰呈现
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
            temperature=0.2,
            max_tokens=4000,
        )
        structured = response.get("content", "").strip()
        if structured and len(structured) >= 100:
            return structured
    except Exception as e:
        log.warning(f"[crawl_url] LLM 结构化失败，回退到原始文本: {e}")
    return raw_text


def _semantic_chunk(text: str, max_chunk_size: int = 600) -> List[str]:
    """按 Markdown 标题语义分块，保证每个 chunk 内容完整"""
    import re

    sections = re.split(r'\n(?=## )', text)
    chunks = []
    for sec in sections:
        sec = sec.strip()
        if not sec:
            continue
        if len(sec) <= max_chunk_size:
            chunks.append(sec)
        else:
            paragraphs = sec.split('\n')
            current = []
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


if __name__ == "__main__":
    import logging as _logging
    _logging.getLogger("fastmcp").setLevel(_logging.WARNING)
    mcp.run(transport="stdio")
