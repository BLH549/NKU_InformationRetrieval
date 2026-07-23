from __future__ import annotations

import sqlite3

from app.config import DB_PATH, ensure_dirs


def main() -> None:
    ensure_dirs()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("CREATE INDEX IF NOT EXISTS ix_links_source_target ON links(source_url, target_url)")
        conn.execute("CREATE INDEX IF NOT EXISTS ix_links_target_source ON links(target_url, source_url)")
        conn.execute("ANALYZE")
        conn.commit()
    print("database optimized")


if __name__ == "__main__":
    main()
