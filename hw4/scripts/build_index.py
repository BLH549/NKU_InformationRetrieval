from __future__ import annotations

from app.indexer import build_indices, compute_pagerank, index_all


def main() -> None:
    count = compute_pagerank()
    print(f"computed PageRank for {count} pages")
    build_indices()
    pages, docs = index_all()
    print(f"indexed pages={pages} docs={docs}")


if __name__ == "__main__":
    main()
