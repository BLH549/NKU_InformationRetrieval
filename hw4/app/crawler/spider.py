from __future__ import annotations

import asyncio
import hashlib
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib import robotparser
from urllib.parse import urlparse

import httpx
from sqlalchemy import select

from app.config import ALLOWED_DOMAINS, RAW_PAGE_DIR, SAVE_RAW_HTML, SNAPSHOT_DIR, USER_AGENT, ensure_dirs
from app.crawler.documents import download_and_extract, record_document_link
from app.crawler.parser import is_allowed, parse_html
from app.db.models import Link, Page, SessionLocal, init_db


@dataclass
class CrawlResult:
    fetched: int = 0
    skipped: int = 0
    failed: int = 0
    discovered: int = 0
    errors: list[str] = field(default_factory=list)


ProgressCallback = Callable[[CrawlResult, int, float], None]


class PoliteCrawler:
    def __init__(
        self,
        seeds: list[str],
        limit: int = 1000,
        delay: float = 0.8,
        resume: bool = True,
        download_docs: bool = True,
        max_docs_per_page: int = 3,
        max_doc_size_mb: int = 20,
        max_doc_total_gb: float = 5,
        progress_every: int = 100,
        progress_callback: ProgressCallback | None = None,
        save_links: bool = True,
    ) -> None:
        self.queue = deque(seeds)
        self.limit = limit
        self.delay = delay
        self.seen: set[str] = set(seeds)
        self.robots: dict[str, robotparser.RobotFileParser] = {}
        self.resume = resume
        self.download_docs = download_docs
        self.max_docs_per_page = max_docs_per_page
        self.max_doc_size_mb = max_doc_size_mb
        self.max_doc_total_gb = max_doc_total_gb
        self.progress_every = progress_every
        self.progress_callback = progress_callback
        self._last_progress_fetched = -1
        self.save_links = save_links

    async def crawl(self) -> CrawlResult:
        ensure_dirs()
        init_db()
        if self.resume:
            self._load_resume_frontier()
        result = CrawlResult()
        start = time.monotonic()
        async with httpx.AsyncClient(
            headers={"User-Agent": USER_AGENT},
            timeout=15.0,
            follow_redirects=True,
        ) as client:
            while self.queue and result.fetched < self.limit:
                url = self.queue.popleft()
                if not is_allowed(url, ALLOWED_DOMAINS) or not await self._can_fetch(client, url):
                    result.skipped += 1
                    continue
                if self._page_exists(url):
                    result.skipped += 1
                    continue
                try:
                    response = await client.get(url)
                    content_type = response.headers.get("content-type", "")
                    if response.status_code >= 400 or "text/html" not in content_type:
                        result.skipped += 1
                        continue
                    final_url = str(response.url)
                    if self._page_exists(final_url):
                        result.skipped += 1
                        continue
                    html = response.text
                    parsed = parse_html(html, final_url)
                    self._save_page(final_url, html, parsed.title, parsed.content, parsed.links)
                    result.fetched += 1
                    for doc_url in parsed.document_links:
                        record_document_link(doc_url, final_url)
                    for doc_url in parsed.document_links[: self.max_docs_per_page if self.download_docs else 0]:
                        try:
                            await download_and_extract(
                                doc_url,
                                final_url,
                                max_size_mb=self.max_doc_size_mb,
                                max_total_gb=self.max_doc_total_gb,
                            )
                        except Exception as exc:
                            result.errors.append(f"{doc_url}: {exc}")
                    for link in parsed.links:
                        if link not in self.seen and is_allowed(link, ALLOWED_DOMAINS):
                            self.seen.add(link)
                            self.queue.append(link)
                            result.discovered += 1
                    self._report_progress(result, start)
                except Exception as exc:  # network errors should not stop long crawls
                    result.failed += 1
                    result.errors.append(f"{url}: {exc}")
                await asyncio.sleep(self.delay)
        self._report_progress(result, start, force=True)
        return result

    def _report_progress(self, result: CrawlResult, start: float, force: bool = False) -> None:
        if self.progress_callback is None or self.progress_every <= 0:
            return
        if force and self._last_progress_fetched == result.fetched:
            return
        if not force and result.fetched % self.progress_every != 0:
            return
        elapsed = max(time.monotonic() - start, 0.001)
        self.progress_callback(result, len(self.queue), elapsed)
        self._last_progress_fetched = result.fetched

    def _load_resume_frontier(self) -> None:
        with SessionLocal() as session:
            crawled = {row[0] for row in session.execute(select(Page.url)).all()}
            targets = [row[0] for row in session.execute(select(Link.target_url)).all()]
        self.seen.update(crawled)
        for target in targets:
            if target not in crawled and target not in self.seen and is_allowed(target, ALLOWED_DOMAINS):
                self.seen.add(target)
                self.queue.append(target)

    def _page_exists(self, url: str) -> bool:
        with SessionLocal() as session:
            return session.scalar(select(Page.id).where(Page.url == url)) is not None

    async def _can_fetch(self, client: httpx.AsyncClient, url: str) -> bool:
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in self.robots:
            rp = robotparser.RobotFileParser()
            rp.set_url(f"{base}/robots.txt")
            try:
                response = await client.get(f"{base}/robots.txt")
                rp.parse(response.text.splitlines())
            except Exception:
                rp.parse([])
            self.robots[base] = rp
        return self.robots[base].can_fetch(USER_AGENT, url)

    def _save_page(self, url: str, html: str, title: str, content: str, links: list[str]) -> None:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        raw_path = RAW_PAGE_DIR / f"{digest}.html"
        snapshot_path = SNAPSHOT_DIR / f"{digest}.html"
        if SAVE_RAW_HTML:
            raw_path.write_text(html, encoding="utf-8")
        snapshot_path.write_text(html, encoding="utf-8")

        with SessionLocal() as session:
            existing = session.scalar(select(Page).where(Page.url == url))
            page = existing or Page(url=url)
            page.title = title[:500]
            page.content = content
            page.site = urlparse(url).netloc
            page.snapshot_path = str(Path(snapshot_path).relative_to(SNAPSHOT_DIR.parent))
            session.add(page)
            if self.save_links:
                allowed_targets = [target for target in links if is_allowed(target, ALLOWED_DOMAINS)]
                existing_targets = set()
                if existing:
                    existing_targets = {
                        row[0]
                        for row in session.execute(select(Link.target_url).where(Link.source_url == url)).all()
                    }
                for target in allowed_targets:
                    if target not in existing_targets:
                        session.add(Link(source_url=url, target_url=target))
            session.commit()
