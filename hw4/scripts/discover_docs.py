from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

from app.config import DATA_DIR
from app.crawler.parser import parse_html
from app.db.models import Document, Page, SessionLocal, init_db


DOC_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".xls"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Discover document links from saved page snapshots.")
    parser.add_argument("--limit", type=int, default=0, help="Maximum pages to scan. 0 means all.")
    parser.add_argument("--offset", type=int, default=0, help="Skip this many pages first.")
    parser.add_argument("--checkpoint", default="data/discover_docs_checkpoint.json")
    parser.add_argument("--resume", action="store_true", help="Resume from checkpoint offset.")
    args = parser.parse_args()

    init_db()
    checkpoint_path = Path(args.checkpoint)
    start_offset = args.offset
    if args.resume and checkpoint_path.exists():
        start_offset = int(json.loads(checkpoint_path.read_text(encoding="utf-8")).get("next_offset", args.offset))
    scanned = 0
    seen_links = 0
    inserted = 0
    with SessionLocal() as session:
        query = session.query(Page).order_by(Page.id).offset(start_offset)
        if args.limit:
            query = query.limit(args.limit)
        pages = query.all()
        existing = {row[0] for row in session.query(Document.url).all()}

        for page in pages:
            if not page.snapshot_path:
                continue
            path = DATA_DIR / page.snapshot_path
            if not path.exists():
                continue
            parsed = parse_html(path.read_text(encoding="utf-8", errors="ignore"), page.url)
            scanned += 1
            for doc_url in parsed.document_links:
                seen_links += 1
                if doc_url in existing:
                    continue
                suffix = Path(urlparse(doc_url).path).suffix.lower()
                if suffix not in DOC_EXTENSIONS:
                    continue
                existing.add(doc_url)
                session.add(
                    Document(
                        url=doc_url,
                        filename=Path(urlparse(doc_url).path).name,
                        file_type=suffix.lstrip("."),
                        source_page=page.url,
                        content="",
                        local_path="",
                    )
                )
                inserted += 1
            if scanned % 1000 == 0:
                session.commit()
                _write_checkpoint(checkpoint_path, start_offset + scanned)
                print(
                    f"offset={start_offset} scanned={scanned} next_offset={start_offset + scanned} "
                    f"document_links_seen={seen_links} inserted={inserted}",
                    flush=True,
                )
        session.commit()
    _write_checkpoint(checkpoint_path, start_offset + scanned)
    print(
        f"offset={start_offset} scanned={scanned} next_offset={start_offset + scanned} "
        f"document_links_seen={seen_links} inserted={inserted}"
    )


def _write_checkpoint(path: Path, next_offset: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"next_offset": next_offset}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
