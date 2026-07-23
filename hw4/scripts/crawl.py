from __future__ import annotations

import argparse
import asyncio
import math
from urllib.parse import urlparse

from app.config import DEFAULT_SEEDS
from app.crawler import PoliteCrawler
from app.db.models import Link, Page, SessionLocal, init_db
from app.utils.awake import KeepAwake


def main() -> None:
    parser = argparse.ArgumentParser(description="Crawl NKU pages politely.")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--delay", type=float, default=0.8)
    parser.add_argument("--seed", action="append", default=[])
    parser.add_argument("--seed-host", action="append", default=[], help="Load uncrawled URLs for this host from DB links.")
    parser.add_argument("--seed-host-limit", type=int, default=5000, help="Maximum DB frontier URLs loaded from seed hosts.")
    parser.add_argument("--no-resume", action="store_true", help="Do not load unfinished links from the database.")
    parser.add_argument("--no-docs", action="store_true", help="Do not download PDF/DOCX/XLSX attachments.")
    parser.add_argument("--max-docs-per-page", type=int, default=3)
    parser.add_argument("--max-doc-size-mb", type=int, default=20)
    parser.add_argument("--max-doc-total-gb", type=float, default=5)
    parser.add_argument("--keep-awake", action="store_true", help="Prevent Windows sleep while crawling.")
    parser.add_argument("--keep-display-awake", action="store_true", help="Also keep the display on while crawling.")
    parser.add_argument("--progress-every", type=int, default=100, help="Print progress every N fetched pages. Use 0 to disable.")
    parser.add_argument("--no-save-links", action="store_true", help="Do not persist outgoing links. Useful for final page-count sprint.")
    args = parser.parse_args()

    seeds = list(args.seed)
    if args.seed_host:
        seeds.extend(_load_host_frontier(args.seed_host, args.seed_host_limit))
    if not seeds:
        seeds = DEFAULT_SEEDS
    with KeepAwake(enabled=args.keep_awake or args.keep_display_awake, display=args.keep_display_awake):
        if args.keep_awake or args.keep_display_awake:
            print("keep-awake=on")
        result = asyncio.run(
            PoliteCrawler(
                seeds=seeds,
                limit=args.limit,
                delay=args.delay,
                resume=not args.no_resume,
                download_docs=not args.no_docs,
                max_docs_per_page=args.max_docs_per_page,
                max_doc_size_mb=args.max_doc_size_mb,
                max_doc_total_gb=args.max_doc_total_gb,
                progress_every=args.progress_every,
                progress_callback=lambda result, queue_size, elapsed: _print_progress(
                    result, queue_size, elapsed, args.limit
                ),
                save_links=not args.no_save_links,
            ).crawl()
        )
    print(f"fetched={result.fetched} skipped={result.skipped} failed={result.failed} discovered={result.discovered}")
    if result.errors:
        print("sample errors:")
        for error in result.errors[:10]:
            print(error)


def _print_progress(result, queue_size: int, elapsed: float, limit: int) -> None:
    rate = result.fetched / elapsed if elapsed else 0.0
    eta = "unknown"
    if rate > 0:
        eta_seconds = max(0, (limit - result.fetched) / rate)
        eta = _format_duration(eta_seconds)
    print(
        "progress "
        f"fetched={result.fetched} skipped={result.skipped} failed={result.failed} "
        f"discovered={result.discovered} queue={queue_size} "
        f"rate={rate:.2f}/s elapsed={_format_duration(elapsed)} eta_batch={eta}",
        flush=True,
    )


def _format_duration(seconds: float) -> str:
    seconds = int(math.ceil(seconds))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}h{minutes:02d}m{secs:02d}s"
    if minutes:
        return f"{minutes}m{secs:02d}s"
    return f"{secs}s"


def _load_host_frontier(hosts: list[str], limit: int) -> list[str]:
    init_db()
    wanted = {host.lower() for host in hosts}
    seeds: list[str] = []
    seen: set[str] = set()
    with SessionLocal() as session:
        crawled_keys = {
            _frontier_key(row[0])
            for row in session.query(Page.url).yield_per(10000)
            if urlparse(row[0]).netloc.lower() in wanted
        }
        for (url,) in session.query(Link.target_url).yield_per(10000):
            if len(seeds) >= limit:
                break
            normalized = _frontier_key(url)
            if normalized in seen or normalized in crawled_keys:
                continue
            host = urlparse(url).netloc.lower()
            if host in wanted:
                seen.add(normalized)
                seeds.append(url)
    print(f"loaded_host_frontier={len(seeds)} hosts={','.join(hosts)}")
    return seeds


def _frontier_key(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"
    return f"{host}{path}?{parsed.query}"


if __name__ == "__main__":
    main()
