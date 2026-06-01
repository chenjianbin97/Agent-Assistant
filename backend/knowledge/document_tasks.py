"""
arq 后台任务：文档处理。

替代 Celery，原生支持 asyncio，彻底消除 event loop hack。
"""
import uuid
import datetime
import hashlib
import re
from typing import List

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import get_settings
from core.database import AsyncSessionLocal
from core.logging import log
from models import Document, DocumentChunk, KnowledgeBase
from services.llm import EmbeddingService

settings = get_settings()


# ========== 技术错误 -> 用户友好提示映射 ==========

ERROR_HINTS = {
    "Stream has ended unexpectedly": "文件可能损坏，建议重新下载后上传",
    "Failed to extract text from PDF": "无法提取PDF文字，可能是扫描版或已加密，请尝试用Adobe Acrobat另存为后上传",
    "password": "文件已加密，请上传未加密版本",
    "encrypted": "文件已加密，请上传未加密版本",
    "No text content extracted": "文档内容为空，无法处理",
    "Unsupported file type": "不支持的文件格式",
    "PDF extraction error": "PDF解析失败，可能文件已损坏",
    "DOCX extraction error": "Word文档解析失败，可能文件已损坏",
}


def _map_error_to_hint(error_msg: str) -> str:
    """将技术错误信息映射为用户友好的提示。"""
    for key, hint in ERROR_HINTS.items():
        if key.lower() in error_msg.lower():
            return hint
    if "pdf" in error_msg.lower():
        return f"PDF处理失败，可能是扫描版或已加密。错误详情: {error_msg[:50]}"
    if "docx" in error_msg.lower() or "word" in error_msg.lower():
        return f"Word文档处理失败。错误详情: {error_msg[:50]}"
    return error_msg


# ========== arq 任务函数 ==========

async def process_document_task(ctx, doc_id: str) -> dict:
    """处理文档：提取文本、分块、Embedding、存入 Qdrant。"""
    log.info(f"[arq] process_document_task 开始: {doc_id}")
    async with AsyncSessionLocal() as db:
        processor = DocumentProcessor(db)
        try:
            success = await processor.process_document(doc_id)
            return {"doc_id": doc_id, "success": success}
        except Exception as e:
            log.error(f"[arq] process_document_task 错误: {e}")
            return {"doc_id": doc_id, "success": False, "error": str(e)}


# ========== DocumentProcessor（完全 async） ==========

class DocumentProcessor:
    """异步文档处理器，供 arq worker 使用。"""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.embedding_service = EmbeddingService()

    async def process_document(self, doc_id: str) -> bool:
        """处理文档。"""
        log.info(f"开始处理文档: {doc_id}")

        result = await self.db.execute(select(Document).where(Document.id == doc_id))
        doc = result.scalar_one_or_none()
        if not doc:
            log.error(f"文档不存在: {doc_id}")
            return False

        try:
            await self._cleanup_existing_chunks(doc)

            text = await self._extract_text(doc.file_path, doc.file_type)
            if not text or not text.strip():
                raise ValueError("No text content extracted from document")

            log.info(f"从 {doc.original_filename} 提取了 {len(text)} 字符")

            result = await self.db.execute(
                select(KnowledgeBase).where(KnowledgeBase.id == doc.kb_id)
            )
            kb = result.scalar_one_or_none()
            chunk_size = kb.chunk_size if kb else 512
            chunk_overlap = kb.chunk_overlap if kb else 50

            chunks = self._chunk_text(text, chunk_size, chunk_overlap)
            log.info(f"文档分块完成: {len(chunks)} 块")

            chunk_ids = self._save_chunks(doc, chunks)
            await self.db.flush()  # persist chunk rows so _embed_and_store UPDATE can match them

            if not await self._embed_and_store(doc, chunks, chunk_ids):
                raise RuntimeError("Failed to store vectors in Qdrant")

            doc.status = "completed"
            doc.chunk_count = len(chunk_ids)
            doc.processed_at = datetime.datetime.now()

            if kb:
                kb.total_chunks += len(chunk_ids)

            await self.db.commit()
            log.info(f"文档处理完成: {doc_id}")
            return True

        except Exception as e:
            log.error(f"文档处理失败: {doc_id}, 错误: {e}")
            await self.db.rollback()
            doc.status = "error"
            doc.error_message = _map_error_to_hint(str(e))
            await self.db.commit()
            return False

    async def _extract_text(self, file_path: str, file_type: str = "") -> str:
        """使用 MarkItDown 提取文本。"""
        import asyncio
        try:
            from markitdown import MarkItDown

            def _convert():
                md = MarkItDown()
                result = md.convert(file_path)
                return result.text_content.strip()

            return await asyncio.to_thread(_convert)
        except Exception as e:
            log.error(f"MarkItDown 提取错误: {e}")
            raise ValueError(f"Failed to extract text via MarkItDown: {e}")

    # ------------------------------------------------------------------
    # Markdown 语义分块
    # ------------------------------------------------------------------

    # 分块大小: 400 字符 ≈ 200-300 tokens, BGE 模型上限 512 tokens, 留足边际
    _MAX_CHUNK_SIZE = 400
    _MIN_CHUNK_SIZE = 80

    @classmethod
    def _chunk_text(cls, text: str, chunk_size: int = 512, overlap: int = 0) -> List[str]:  # noqa: ARG003
        """Markdown 语义分块 —— 按标题、表格、代码块边界切分。

        规则（优先级从高到低）：
        1. 围栏代码块 (```) → 独占一个 chunk
        2. 表格 (|...|) → 独占一个 chunk
        3. ## / ### 标题段 → 标题 + 内容在一起
        4. 单段 > _MAX_CHUNK_SIZE → 按段落边界再分
        5. 单段 < _MIN_CHUNK_SIZE → 合并到相邻 chunk
        6. 其他 → 自然段落聚集，不超过 _MAX_CHUNK_SIZE

        不使用 overlap —— 边界分块不会从中切断语义单位。
        chunk_size/overlap 参数保留以兼容调用方。
        """
        if not text or not text.strip():
            return []

        text = text.replace("\r\n", "\n").replace("\r", "\n")

        blocks = cls._parse_semantic_blocks(text)
        chunks = cls._assemble_chunks(blocks)
        return chunks

    @classmethod
    def _parse_semantic_blocks(cls, text: str) -> List[str]:
        """将 Markdown 文本解析为语义块列表。"""
        blocks = []

        # 按空行分段作为初始单元，然后识别表格/代码块/标题
        raw_paragraphs = text.split("\n\n")
        i = 0
        while i < len(raw_paragraphs):
            para = raw_paragraphs[i].strip()
            if not para:
                i += 1
                continue

            # 检测围栏代码块开始 (```x)
            if para.startswith("```"):
                code_content = [para]
                i += 1
                while i < len(raw_paragraphs):
                    code_content.append(raw_paragraphs[i])
                    if raw_paragraphs[i].strip().endswith("```"):
                        i += 1
                        break
                    i += 1
                blocks.append("\n\n".join(code_content))
                continue

            # 检测表格 (至少2行以 | 开头)
            lines = para.split("\n")
            pipe_lines = [l for l in lines if l.strip().startswith("|")]
            if len(pipe_lines) >= 2:
                # 可能是表格，检查是否有分隔行 (|---|---|)
                has_separator = any(re.match(r'^\|[\s\-:|]+\|$', l) for l in pipe_lines)
                if has_separator:
                    blocks.append(para)
                    i += 1
                    continue

            # 检测标题段 (以 # 开头)
            if re.match(r'^#{1,3}\s', para):
                heading_block = [para]
                i += 1
                # 收集该标题下的内容，直到遇到下一个标题或表格/代码块
                while i < len(raw_paragraphs):
                    next_para = raw_paragraphs[i].strip()
                    if not next_para:
                        i += 1
                        continue
                    if (re.match(r'^#{1,3}\s', next_para)
                            or next_para.startswith("```")
                            or (next_para.strip().startswith("|")
                                and sum(1 for l in next_para.split("\n") if l.strip().startswith("|")) >= 2
                                and any(re.match(r'^\|[\s\-:|]+\|$', l) for l in next_para.split("\n")))):
                        break
                    heading_block.append(next_para)
                    i += 1
                blocks.append("\n\n".join(heading_block))
                continue

            blocks.append(para)
            i += 1

        return blocks

    @classmethod
    def _assemble_chunks(cls, blocks: List[str]) -> List[str]:
        """将语义块组装为大小合适的 chunk。"""
        chunks = []
        current = ""
        current_size = 0

        for block in blocks:
            block_size = len(block)

            # 大块：内部再按段落分
            if block_size > cls._MAX_CHUNK_SIZE:
                if current.strip():
                    chunks.append(current.strip())
                    current = ""
                    current_size = 0
                sub_chunks = cls._split_large_block(block)
                chunks.extend(sub_chunks)
                continue

            # 小块：合并
            if current_size + block_size + 2 > cls._MAX_CHUNK_SIZE:
                if current.strip():
                    chunks.append(current.strip())
                current = block
                current_size = block_size
            else:
                if current:
                    current += "\n\n" + block
                    current_size += 2 + block_size
                else:
                    current = block
                    current_size = block_size

        # 末尾小块尝试合并到上一个 chunk
        if current.strip():
            if (current_size < cls._MIN_CHUNK_SIZE
                    and chunks
                    and len(chunks[-1]) + current_size + 2 <= cls._MAX_CHUNK_SIZE):
                chunks[-1] = chunks[-1] + "\n\n" + current.strip()
            else:
                chunks.append(current.strip())

        return chunks

    @classmethod
    def _split_large_block(cls, text: str) -> List[str]:
        """将超大语义块按段落边界分拆，不保留 overlap。

        保证标题行不会单独成为一个 chunk —— 标题总是和后续内容在一起。
        """
        paragraphs = text.split("\n\n")
        paragraphs = [p.strip() for p in paragraphs if p.strip()]

        chunks = []
        current = ""
        current_size = 0
        pending_heading = ""  # 暂存孤立标题，等待合并到下一个 chunk

        for para in paragraphs:
            para_size = len(para)
            is_heading = bool(re.match(r'^#{1,3}\s', para))

            # 标题行：暂存，不单独成 chunk
            if is_heading and para_size < cls._MIN_CHUNK_SIZE:
                if current.strip():
                    chunks.append(current.strip())
                    current = ""
                    current_size = 0
                pending_heading = para
                continue

            # 将悬挂的标题前置
            if pending_heading:
                para = pending_heading + "\n\n" + para
                para_size = len(para)
                pending_heading = ""

            # 单段超大：按句切分
            if para_size > cls._MAX_CHUNK_SIZE:
                if current.strip():
                    chunks.append(current.strip())
                    current = ""
                    current_size = 0
                sub_chunks = cls._split_by_sentences(para)
                chunks.extend(sub_chunks)
                continue

            if current_size + para_size + 2 > cls._MAX_CHUNK_SIZE:
                if current.strip():
                    chunks.append(current.strip())
                current = para
                current_size = para_size
            else:
                if current:
                    current += "\n\n" + para
                    current_size += 2 + para_size
                else:
                    current = para
                    current_size = para_size

        # 收尾：悬挂的标题合并到最后一个 chunk
        if pending_heading:
            if chunks:
                chunks[-1] = pending_heading + "\n\n" + chunks[-1]
            else:
                chunks.append(pending_heading)
            pending_heading = ""

        if current.strip():
            if current_size < cls._MIN_CHUNK_SIZE and chunks:
                chunks[-1] = chunks[-1] + "\n\n" + current.strip()
            else:
                chunks.append(current.strip())

        return chunks

    @classmethod
    def _split_by_sentences(cls, text: str) -> List[str]:
        """按句子边界切分长文本，不保留 overlap。"""
        sentence_pattern = r'([。！？.!?\n]+)'
        parts = re.split(sentence_pattern, text)
        sentences = []
        i = 0
        while i < len(parts):
            if i + 1 < len(parts):
                sentences.append(parts[i] + parts[i + 1])
                i += 2
            else:
                sentences.append(parts[i])
                i += 1
        sentences = [s for s in sentences if s.strip()]

        chunks = []
        current = ""
        current_size = 0

        for sent in sentences:
            sent_size = len(sent)
            if current_size + sent_size <= cls._MAX_CHUNK_SIZE:
                current += sent
                current_size += sent_size
            else:
                if current.strip():
                    chunks.append(current.strip())
                if sent_size > cls._MAX_CHUNK_SIZE:
                    # 单个句子超过 max_size：按字符硬切（极端情况）
                    for j in range(0, sent_size, cls._MAX_CHUNK_SIZE):
                        chunks.append(sent[j:j + cls._MAX_CHUNK_SIZE])
                    current = ""
                    current_size = 0
                else:
                    current = sent
                    current_size = sent_size

        if current.strip():
            if len(current) < cls._MIN_CHUNK_SIZE and chunks:
                chunks[-1] = chunks[-1] + "\n\n" + current.strip()
            else:
                chunks.append(current.strip())

        return chunks

    def _save_chunks(self, doc: Document, chunks: List[str]) -> List[str]:
        """保存 chunks 到数据库 — content 直接写入，embedding/tsvector 稍后由 _embed_and_store 更新。"""
        valid_chunks = [c for c in chunks if c and c.strip()]
        if len(valid_chunks) < len(chunks):
            log.warning(f"过滤了 {len(chunks) - len(valid_chunks)} 个空块")

        chunk_ids = []
        for seq_idx, text in enumerate(valid_chunks):
            chunk_id = str(uuid.uuid4())
            chunk_ids.append(chunk_id)
            content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
            chunk = DocumentChunk(
                id=chunk_id,
                document_id=doc.id,
                kb_id=doc.kb_id,
                content=text,
                content_hash=content_hash,
                chunk_index=seq_idx,
                token_count=len(text) // 4,
            )
            self.db.add(chunk)
        return chunk_ids

    async def _embed_and_store(self, doc: Document, chunks: List[str], chunk_ids: List[str]) -> bool:
        """Embed chunks and write content + vectors directly to document_chunks."""
        try:
            doc_name = doc.original_filename
            embed_batch_size = 20

            for i in range(0, len(chunks), embed_batch_size):
                batch = chunks[i:i + embed_batch_size]
                batch_ids = chunk_ids[i:i + embed_batch_size]

                batch_vectors = await self.embedding_service.embed_dense(batch)

                for j, chunk_id in enumerate(batch_ids):
                    jieba_tokens = self.embedding_service.tokenize_for_tsvector(batch[j])
                    await self.db.execute(
                        update(DocumentChunk)
                        .where(DocumentChunk.id == chunk_id)
                        .values(
                            content=batch[j],
                            content_hash=hashlib.sha256(batch[j].encode("utf-8")).hexdigest(),
                            embedding=batch_vectors[j],
                            tsvector_content=jieba_tokens,
                        )
                    )

                log.info(f"已写入批次 {i // embed_batch_size + 1} ({len(batch_ids)} 个向量) 到 pgvector")

            log.info(f"共存储 {len(chunk_ids)} 个向量到 pgvector")
            return True

        except Exception as e:
            log.error(f"Embedding 存储错误: {e}")
            raise

    async def _cleanup_existing_chunks(self, doc: Document) -> int:
        """清理文档已有的 chunks 和向量。"""
        result = await self.db.execute(
            select(DocumentChunk).where(DocumentChunk.document_id == doc.id)
        )
        existing_chunks = result.scalars().all()
        if not existing_chunks:
            return 0

        deleted_count = len(existing_chunks)
        for chunk in existing_chunks:
            await self.db.delete(chunk)

        result = await self.db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == doc.kb_id)
        )
        kb = result.scalar_one_or_none()
        if kb:
            kb.total_chunks = max(0, kb.total_chunks - deleted_count)

        await self.db.commit()
        log.info(f"已清理文档 {doc.id} 的 {deleted_count} 个旧块")
        return deleted_count
