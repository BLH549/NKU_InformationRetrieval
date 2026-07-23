from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select

from app.db.models import Link, Page, SessionLocal, init_db


def compute_pagerank() -> int:
    init_db()
    with SessionLocal() as session:
        pages = session.scalars(select(Page)).all()
        known_urls = {page.url for page in pages}
        outlinks: dict[str, set[str]] = {url: set() for url in known_urls}
        for link in session.scalars(select(Link)).all():
            if link.source_url in known_urls and link.target_url in known_urls:
                outlinks[link.source_url].add(link.target_url)
        if not known_urls:
            return 0
        scores = _pagerank(outlinks)
        for page in pages:
            page.pagerank = float(scores.get(page.url, 0.0))
            session.add(page)
        session.commit()
        return len(pages)


def _pagerank(outlinks: dict[str, set[str]], damping: float = 0.85, iterations: int = 50) -> dict[str, float]:
    urls = list(outlinks)
    total = len(urls)
    if total == 0:
        return {}
    scores = {url: 1.0 / total for url in urls}
    base = (1.0 - damping) / total

    for _ in range(iterations):
        incoming = defaultdict(float)
        dangling_score = 0.0
        for url, targets in outlinks.items():
            if not targets:
                dangling_score += scores[url] / total
                continue
            share = scores[url] / len(targets)
            for target in targets:
                incoming[target] += share
        scores = {url: base + damping * (incoming[url] + dangling_score) for url in urls}
    return scores
