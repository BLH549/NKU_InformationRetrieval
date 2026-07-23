from __future__ import annotations

import argparse
import asyncio
import time
from pathlib import Path

from sqlalchemy import or_, select

from app.config import DOC_DIR, MAX_DOC_SIZE_MB, MAX_DOC_TOTAL_GB
from app.crawler.documents import download_and_extract
from app.db.models import Document, SessionLocal, init_db
from app.utils.awake import KeepAwake


async def run(limit: int, max_size_mb: int, max_total_gb: float) -> tuple[int, int, int]:
    init_db()
    with SessionLocal() as session:
        docs = list(
            session.scalars(
                select(Document)
                .where(or_(Document.local_path == "", Document.local_path.is_(None)))
                .order_by(Document.id)
                .limit(limit)
            )
        )
    downloaded = 0
    failed = 0
    skipped = 0
    start = time.monotonic()
    for index, doc in enumerate(docs, start=1):
        before_size = _dir_size(DOC_DIR)
        try:
            result = await download_and_extract(
                doc.url,
                doc.source_page,
                max_size_mb=max_size_mb,
                max_total_gb=max_total_gb,
            )
            if result and result.local_path:
                if result.local_path.startswith(("SKIPPED:", "FAILED:")):
                    skipped += 1
                else:
                    downloaded += 1
            elif _dir_size(DOC_DIR) == before_size:
                skipped += 1
        except Exception as exc:
            failed += 1
            _mark_failed(doc.id, str(exc))
            print(f"error {doc.url}: {exc}", flush=True)
        if index % 50 == 0:
            elapsed = max(time.monotonic() - start, 0.001)
            rate = index / elapsed
            print(
                f"progress checked={index}/{len(docs)} downloaded={downloaded} skipped={skipped} "
                f"failed={failed} rate={rate:.2f}/s docs_size={_format_size(_dir_size(DOC_DIR))}",
                flush=True,
            )
    return downloaded, skipped, failed


def main() -> None:
    parser = argparse.ArgumentParser(description="Download recorded document links.")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--max-doc-size-mb", type=int, default=MAX_DOC_SIZE_MB)
    parser.add_argument("--max-doc-total-gb", type=float, default=MAX_DOC_TOTAL_GB)
    parser.add_argument("--keep-awake", action="store_true")
    args = parser.parse_args()

    with KeepAwake(enabled=args.keep_awake):
        downloaded, skipped, failed = asyncio.run(run(args.limit, args.max_doc_size_mb, args.max_doc_total_gb))
    print(f"downloaded={downloaded} skipped={skipped} failed={failed}")


def _dir_size(path: Path) -> int:
    return sum(file.stat().st_size for file in path.glob("*") if file.is_file())


def _format_size(size: int) -> str:
    if size >= 1024**3:
        return f"{size / 1024**3:.2f}GB"
    if size >= 1024**2:
        return f"{size / 1024**2:.1f}MB"
    return f"{size / 1024:.1f}KB"


def _mark_failed(doc_id: int, reason: str) -> None:
    with SessionLocal() as session:
        doc = session.get(Document, doc_id)
        if doc:
            doc.local_path = f"FAILED: {reason[:500]}"
            session.add(doc)
            session.commit()


if __name__ == "__main__":
    main()
