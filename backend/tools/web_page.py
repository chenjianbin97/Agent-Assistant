"""
Web page scraping service.
Extracts clean content from URLs and stores in database.
"""
import hashlib
import uuid
from datetime import datetime
from typing import Optional, List
import httpx
import trafilatura
from bs4 import BeautifulSoup
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, func
import tldextract

from core.logging import log
from core.exceptions import ValidationError
from models import WebPage


class WebPageService:
    """Web page scraping and storage service."""

    def __init__(self):
        # Lazy imports to avoid circular dependency
        from llm.embedding import EmbeddingService
        self.embedding_service = EmbeddingService()

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL."""
        extracted = tldextract.extract(url)
        return f"{extracted.domain}.{extracted.suffix}" if extracted.suffix else extracted.domain

    def _compute_content_hash(self, content: str) -> str:
        """Compute SHA256 hash of content for change detection."""
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    def _chunk_text(self, text: str, chunk_size: int = 512, overlap: int = 50) -> List[str]:
        """Split text into chunks with overlap."""
        chunks = []
        start = 0
        text_len = len(text)

        while start < text_len:
            end = start + chunk_size
            chunk = text[start:end]

            # Try to break at sentence boundary
            if end < text_len:
                for sep in [". ", "。", "！", "？", "\n", ". "]:
                    last_sep = chunk.rfind(sep)
                    if last_sep > chunk_size * 0.5:
                        chunk = chunk[:last_sep + len(sep)]
                        end = start + len(chunk)
                        break

            chunks.append(chunk)
            start = end - overlap
            if start < 0:
                start = 0

        return chunks

    async def fetch_web_page(
        self,
        db: AsyncSession,
        url: str,
        owner_id: str,
    ) -> WebPage:
        """
        Fetch a URL, extract clean content and store in database.

        Args:
            db: Database session
            url: URL to fetch
            owner_id: ID of the user who owns this web page

        Returns:
            WebPage model instance
        """
        domain = self._extract_domain(url)

        # Check if URL already exists for this user first (to avoid duplicate records)
        existing = await self.get_web_page_by_url(db, url, owner_id)
        is_refresh = existing is not None

        if is_refresh:
            # Refresh existing page
            web_page = existing
            web_page.status = "pending"
            web_page.error_message = None
        else:
            # Create new record
            web_page_id = str(uuid.uuid4())
            web_page = WebPage(
                id=web_page_id,
                owner_id=owner_id,
                url=url,
                domain=domain,
                status="pending",
            )
            db.add(web_page)
        await db.commit()
        await db.refresh(web_page)

        try:
            # Fetch the page
            async with httpx.AsyncClient(
                timeout=15.0,
                follow_redirects=True,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                },
            ) as client:
                response = await client.get(url)
                response.raise_for_status()
                html_content = response.text


            # Extract content using trafilatura with multiple strategies
            title = ""
            content = ""

            # Try trafilatura with default settings first
            extracted = trafilatura.extract(html_content, url=url, include_comments=False)
            if extracted and extracted.text:
                title = extracted.title or ""
                content = extracted.text
            else:
                # Try trafilatura with favor_precision (try harder to get content)
                extracted = trafilatura.extract(
                    html_content,
                    url=url,
                    favor_precision=True,
                    include_comments=False,
                    include_tables=True,
                )
                if extracted and extracted.text:
                    title = extracted.title or ""
                    content = extracted.text

            # Fallback to BeautifulSoup if trafilatura failed
            if not content:
                soup = BeautifulSoup(html_content, "html.parser")

                # Remove script, style, nav, footer, ads, comments
                for tag in soup.find_all(
                    ["script", "style", "nav", "footer", "aside", "header", "noscript", "iframe"]
                ):
                    tag.decompose()

                # Remove comments
                for comment in soup.find_all(string=lambda t: isinstance(t, object)):
                    if hasattr(comment, "parent") and comment.parent:
                        try:
                            comment.parent.decompose()
                        except Exception:
                            pass

                # Try to find title from multiple sources
                title_tag = soup.find("title")
                if title_tag:
                    title = title_tag.get_text().strip()
                else:
                    og_title = soup.find("meta", property="og:title")
                    if og_title:
                        title = og_title.get("content", "")

                # Try various content selectors (most specific first)
                content = None
                for selector in [
                    "article",
                    '[role="main"]',
                    "main",
                    "#content",
                    "#main",
                    ".content",
                    ".main",
                    ".article",
                    "article.content",
                ]:
                    elem = soup.select_one(selector)
                    if elem and elem.get_text(strip=True):
                        content = elem.get_text(separator="\n", strip=True)
                        break

                if not content:
                    # Last resort: body
                    body = soup.find("body")
                    content = body.get_text(separator="\n", strip=True) if body else soup.get_text(separator="\n", strip=True)

                # Clean up whitespace
                content = "\n".join(line.strip() for line in content.split("\n") if line.strip())

            if not content or len(content) < 50:
                raise ValueError("No content could be extracted from the page")

            # Compute content hash for change detection
            content_hash = self._compute_content_hash(content)

            # Update the web_page record
            web_page.content = content
            web_page.title = title
            web_page.content_hash = content_hash
            web_page.status = "completed"
            web_page.last_fetched_at = datetime.now()

            # Chunk content
            chunks = self._chunk_text(content)
            web_page.chunk_count = len(chunks)

            await db.commit()
            await db.refresh(web_page)

            log.info(f"WebPage fetched: id={web_page.id}, url={url}, chunks={len(chunks)}")
            return web_page

        except Exception as e:
            log.error(f"Failed to fetch web page {url}: {e}")
            web_page.status = "error"
            web_page.error_message = str(e)
            await db.commit()
            await db.refresh(web_page)
            return web_page

    async def refresh_web_page(
        self,
        db: AsyncSession,
        web_page_id: str,
        owner_id: str,
    ) -> WebPage:
        """
        Refresh a web page by re-fetching its content.

        Args:
            db: Database session
            web_page_id: ID of the web page to refresh
            owner_id: ID of the owner (for authorization)

        Returns:
            Updated WebPage instance
        """
        web_page = await self.get_web_page_by_id(db, web_page_id)
        if not web_page:
            raise ValueError(f"Web page not found: {web_page_id}")
        if web_page.owner_id != owner_id:
            raise PermissionError("Not authorized to refresh this web page")

        return await self.fetch_web_page(db, web_page.url, owner_id)

    async def delete_web_page(
        self,
        db: AsyncSession,
        web_page_id: str,
        owner_id: str,
    ) -> bool:
        """
        Delete a web page.

        Args:
            db: Database session
            web_page_id: ID of the web page to delete
            owner_id: ID of the owner (for authorization)

        Returns:
            True if deleted successfully
        """
        web_page = await self.get_web_page_by_id(db, web_page_id)
        if not web_page:
            raise ValueError(f"Web page not found: {web_page_id}")
        if web_page.owner_id != owner_id:
            raise PermissionError("Not authorized to delete this web page")

        # Delete from database
        await db.delete(web_page)
        await db.commit()

        log.info(f"WebPage deleted: id={web_page_id}")
        return True

    async def get_web_page_by_id(
        self,
        db: AsyncSession,
        web_page_id: str,
    ) -> Optional[WebPage]:
        """Get a web page by its ID."""
        result = await db.execute(
            select(WebPage).where(WebPage.id == web_page_id)
        )
        return result.scalar_one_or_none()

    async def get_web_page_by_url(
        self,
        db: AsyncSession,
        url: str,
        owner_id: str,
    ) -> Optional[WebPage]:
        """Get a web page by URL and owner."""
        result = await db.execute(
            select(WebPage).where(
                and_(WebPage.url == url, WebPage.owner_id == owner_id)
            )
        )
        return result.scalar_one_or_none()

    async def list_web_pages(
        self,
        db: AsyncSession,
        owner_id: str,
        domain: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[List[WebPage], int]:
        """
        List web pages with optional filters.

        Returns:
            Tuple of (web_pages list, total count)
        """
        conditions = [WebPage.owner_id == owner_id]
        if domain:
            conditions.append(WebPage.domain == domain)
        if status:
            conditions.append(WebPage.status == status)

        # Count total
        count_query = select(func.count(WebPage.id)).where(and_(*conditions))
        count_result = await db.execute(count_query)
        total = count_result.scalar() or 0

        # Query with pagination
        query = (
            select(WebPage)
            .where(and_(*conditions))
            .order_by(desc(WebPage.created_at))
            .offset(offset)
            .limit(limit)
        )
        result = await db.execute(query)
        web_pages = result.scalars().all()

        return list(web_pages), total

