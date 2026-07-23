from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import urlparse

import fitz
import httpx
import xlrd
from docx import Document as DocxDocument
from openpyxl import load_workbook
from sqlalchemy import select

from app.config import DOC_DIR, MAX_DOC_SIZE_MB, MAX_DOC_TOTAL_GB, USER_AGENT, ensure_dirs
from app.db.models import Document, SessionLocal


SKIPPED_PREFIX = "SKIPPED:"
FAILED_PREFIX = "FAILED:"


def record_document_link(url: str, source_page: str) -> Document | None:
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix not in {".pdf", ".docx", ".xlsx", ".xls"}:
        return None
    with SessionLocal() as session:
        existing = session.scalar(select(Document).where(Document.url == url))
        if existing:
            if source_page and not existing.source_page:
                existing.source_page = source_page
                session.add(existing)
                session.commit()
            return existing
        doc = Document(
            url=url,
            filename=Path(urlparse(url).path).name,
            file_type=suffix.lstrip("."),
            source_page=source_page,
            content="",
            local_path="",
        )
        session.add(doc)
        session.commit()
        session.refresh(doc)
        return doc


async def download_and_extract(
    url: str,
    source_page: str,
    max_size_mb: int = MAX_DOC_SIZE_MB,
    max_total_gb: float = MAX_DOC_TOTAL_GB,
) -> Document | None:
    ensure_dirs()
    doc = record_document_link(url, source_page)
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix not in {".pdf", ".docx", ".xlsx", ".xls"}:
        return None
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
    local_path = DOC_DIR / f"{digest}{suffix}"
    if local_path.exists():
        return _update_document(url, source_page, suffix, local_path, extract_text(local_path))
    if _dir_size(DOC_DIR) >= max_total_gb * 1024 * 1024 * 1024:
        _mark_document(url, f"{SKIPPED_PREFIX} doc total size limit reached")
        return None
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=20.0, follow_redirects=True) as client:
        content_length = 0
        try:
            head = await client.head(url)
            content_length = int(head.headers.get("content-length") or 0)
        except Exception:
            content_length = 0
        if content_length and content_length > max_size_mb * 1024 * 1024:
            _mark_document(url, f"{SKIPPED_PREFIX} too large: {content_length} bytes")
            return None
        response = await client.get(url)
        if response.status_code >= 400:
            _mark_document(url, f"{FAILED_PREFIX} http {response.status_code}")
            return None
        if len(response.content) > max_size_mb * 1024 * 1024:
            _mark_document(url, f"{SKIPPED_PREFIX} too large: {len(response.content)} bytes")
            return None
        local_path.write_bytes(response.content)

    content = extract_text(local_path)
    return _update_document(url, source_page, suffix, local_path, content)


def _update_document(url: str, source_page: str, suffix: str, local_path: Path, content: str) -> Document:
    with SessionLocal() as session:
        existing = session.scalar(select(Document).where(Document.url == url))
        doc = existing or Document(url=url)
        doc.filename = Path(urlparse(url).path).name
        doc.file_type = suffix.lstrip(".")
        doc.content = content
        doc.source_page = source_page
        doc.local_path = str(local_path)
        session.add(doc)
        session.commit()
        session.refresh(doc)
        return doc


def _mark_document(url: str, reason: str) -> None:
    with SessionLocal() as session:
        doc = session.scalar(select(Document).where(Document.url == url))
        if doc:
            doc.local_path = reason
            session.add(doc)
            session.commit()


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        with fitz.open(path) as pdf:
            return "\n".join(page.get_text() for page in pdf)
    if suffix == ".docx":
        doc = DocxDocument(path)
        return "\n".join(paragraph.text for paragraph in doc.paragraphs)
    if suffix == ".xlsx":
        workbook = load_workbook(path, read_only=True, data_only=True)
        rows: list[str] = []
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows(values_only=True):
                rows.append(" ".join(str(cell) for cell in row if cell is not None))
        return "\n".join(rows)
    if suffix == ".xls":
        workbook = xlrd.open_workbook(path)
        rows = []
        for sheet in workbook.sheets():
            for row_idx in range(sheet.nrows):
                rows.append(" ".join(str(cell) for cell in sheet.row_values(row_idx) if cell not in ("", None)))
        return "\n".join(rows)
    return ""


def _dir_size(path: Path) -> int:
    return sum(file.stat().st_size for file in path.glob("*") if file.is_file())
