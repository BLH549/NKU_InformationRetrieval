from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select

from app.config import DATA_DIR, DOC_DIR, RAW_PAGE_DIR, SNAPSHOT_DIR
from app.db.models import Document, Link, Page, SessionLocal, init_db
from sqlalchemy import or_


def main() -> None:
    init_db()
    with SessionLocal() as session:
        pages = session.scalar(select(func.count()).select_from(Page))
        docs = session.scalar(select(func.count()).select_from(Document))
        pending_docs = session.scalar(
            select(func.count()).select_from(Document).where(or_(Document.local_path == "", Document.local_path.is_(None)))
        )
        skipped_docs = session.scalar(
            select(func.count()).select_from(Document).where(Document.local_path.like("SKIPPED:%"))
        )
        failed_docs = session.scalar(
            select(func.count()).select_from(Document).where(Document.local_path.like("FAILED:%"))
        )
        links = session.scalar(select(func.count()).select_from(Link))
    print(f"pages={pages}")
    print(f"documents={docs}")
    print(f"documents_pending={pending_docs}")
    print(f"documents_skipped={skipped_docs}")
    print(f"documents_failed={failed_docs}")
    print(f"documents_downloaded={docs - pending_docs - skipped_docs - failed_docs}")
    print(f"links={links}")
    for path in (DATA_DIR, SNAPSHOT_DIR, RAW_PAGE_DIR, DOC_DIR):
        files, size = _path_stats(path)
        print(f"{path.relative_to(DATA_DIR.parent)} files={files} size={_format_size(size)}")


def _path_stats(path: Path) -> tuple[int, int]:
    if not path.exists():
        return 0, 0
    files = [item for item in path.rglob("*") if item.is_file()]
    return len(files), sum(item.stat().st_size for item in files)


def _format_size(size: int) -> str:
    if size >= 1024**3:
        return f"{size / 1024**3:.2f}GB"
    if size >= 1024**2:
        return f"{size / 1024**2:.1f}MB"
    return f"{size / 1024:.1f}KB"


if __name__ == "__main__":
    main()
