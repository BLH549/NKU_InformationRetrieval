from __future__ import annotations

from collections.abc import Iterable

from elasticsearch import Elasticsearch, helpers
from sqlalchemy import func, select

from app.config import DOC_INDEX, ELASTICSEARCH_URL, PAGE_INDEX
from app.db.models import Document, Page, SessionLocal, init_db


def get_es() -> Elasticsearch:
    return Elasticsearch(ELASTICSEARCH_URL)


def build_indices(es: Elasticsearch | None = None) -> None:
    es = es or get_es()
    page_mapping = {
        "settings": {"analysis": {"analyzer": {"default": {"type": "standard"}}}},
        "mappings": {
            "properties": {
                "url": {"type": "keyword"},
                "title": {"type": "text", "fields": {"raw": {"type": "keyword"}}},
                "content": {"type": "text"},
                "anchor_text": {"type": "text"},
                "site": {"type": "keyword"},
                "publish_time": {"type": "keyword"},
                "snapshot_path": {"type": "keyword"},
                "pagerank": {"type": "float"},
            }
        },
    }
    doc_mapping = {
        "mappings": {
            "properties": {
                "url": {"type": "keyword"},
                "filename": {"type": "text"},
                "file_type": {"type": "keyword"},
                "content": {"type": "text"},
                "source_page": {"type": "keyword"},
            }
        }
    }
    for name, body in ((PAGE_INDEX, page_mapping), (DOC_INDEX, doc_mapping)):
        if es.indices.exists(index=name):
            es.indices.delete(index=name)
        es.indices.create(index=name, body=body)


def index_all(es: Elasticsearch | None = None) -> tuple[int, int]:
    init_db()
    es = es or get_es()
    page_count = 0
    doc_count = 0
    with SessionLocal() as session:
        page_count = session.scalar(select(func.count()).select_from(Page)) or 0
        doc_count = session.scalar(select(func.count()).select_from(Document)) or 0
        if page_count:
            helpers.bulk(es, _page_actions(session.scalars(select(Page)).yield_per(500)), chunk_size=500)
        if doc_count:
            helpers.bulk(es, _doc_actions(session.scalars(select(Document)).yield_per(500)), chunk_size=500)
    return page_count, doc_count


def _page_actions(pages: Iterable[Page]) -> Iterable[dict]:
    for page in pages:
        yield {
            "_index": PAGE_INDEX,
            "_id": page.id,
            "_source": {
                "url": page.url,
                "title": page.title,
                "content": page.content,
                "anchor_text": page.anchor_text,
                "site": page.site,
                "publish_time": page.publish_time,
                "snapshot_path": page.snapshot_path,
                "pagerank": page.pagerank,
            },
        }


def _doc_actions(docs: Iterable[Document]) -> Iterable[dict]:
    for doc in docs:
        yield {
            "_index": DOC_INDEX,
            "_id": doc.id,
            "_source": {
                "url": doc.url,
                "filename": doc.filename,
                "file_type": doc.file_type,
                "content": doc.content,
                "source_page": doc.source_page,
            },
        }
