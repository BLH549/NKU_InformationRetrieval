from __future__ import annotations

from dataclasses import dataclass

from elasticsearch import Elasticsearch
from sqlalchemy import select

from app.config import DOC_INDEX, PAGE_INDEX
from app.db.models import QueryLog, SessionLocal, User, init_db
from app.indexer.elastic import get_es


INTEREST_KEYWORDS = {
    "新闻": ["新闻", "新闻网", "报道", "要闻", "媒体"],
    "教务": ["教务", "课程", "考试", "选课", "本科", "教学", "培养"],
    "科研": ["科研", "研究", "项目", "基金", "论文", "课题", "学术"],
    "招生": ["招生", "复试", "录取", "研究生", "本科招生", "报考"],
    "学院": ["学院", "系", "专业", "教师", "师资"],
    "讲座": ["讲座", "论坛", "报告", "会议", "学术活动"],
    "就业": ["就业", "招聘", "宣讲", "实习", "岗位", " career"],
}


@dataclass
class SearchHit:
    id: str
    score: float
    title: str
    url: str
    snippet: str
    snapshot_path: str = ""
    file_type: str = ""


class SearchService:
    def __init__(self, es: Elasticsearch | None = None) -> None:
        self.es = es or get_es()

    def search_pages(self, query: str, user_id: int | None = None, size: int = 10) -> list[SearchHit]:
        self._log_query(query, "site", user_id)
        es_size = max(size, 50) if user_id is not None else size
        body = {
            "query": {
                "function_score": {
                    "query": {
                        "multi_match": {
                            "query": query,
                            "fields": ["title^3", "content", "anchor_text^1.5", "url"],
                        }
                    },
                    "field_value_factor": {
                        "field": "pagerank",
                        "factor": 2.0,
                        "missing": 0.0,
                    },
                    "boost_mode": "sum",
                }
            },
            "highlight": {"fields": {"content": {}, "title": {}}},
            "size": es_size,
        }
        hits = self._run(PAGE_INDEX, body)
        return self._personalize(hits, user_id)[:size]

    def phrase_search(self, phrase: str, user_id: int | None = None, size: int = 10) -> list[SearchHit]:
        self._log_query(phrase, "phrase", user_id)
        body = {
            "query": {
                "multi_match": {
                    "query": phrase,
                    "type": "phrase",
                    "fields": ["title^3", "content", "anchor_text"],
                }
            },
            "highlight": {"fields": {"content": {}, "title": {}}},
            "size": size,
        }
        return self._run(PAGE_INDEX, body)

    def wildcard_search(self, pattern: str, user_id: int | None = None, size: int = 10) -> list[SearchHit]:
        self._log_query(pattern, "wildcard", user_id)
        wildcard = pattern.replace("?", "?").replace("*", "*")
        body = {
            "query": {
                "bool": {
                    "should": [
                        {"wildcard": {"title.raw": {"value": wildcard}}},
                        {"wildcard": {"url": {"value": f"*{wildcard}*"}}},
                        {"query_string": {"query": wildcard, "fields": ["title", "content"]}},
                    ],
                    "minimum_should_match": 1,
                }
            },
            "highlight": {"fields": {"content": {}, "title": {}}},
            "size": size,
        }
        return self._run(PAGE_INDEX, body)

    def document_search(self, query: str, user_id: int | None = None, size: int = 10) -> list[SearchHit]:
        self._log_query(query, "document", user_id)
        body = {
            "query": {
                "multi_match": {
                    "query": query,
                    "fields": ["filename^3", "content"],
                }
            },
            "highlight": {"fields": {"content": {}, "filename": {}}},
            "size": size,
        }
        return self._run(DOC_INDEX, body)

    def query_history(self, user_id: int | None = None, limit: int = 20) -> list[QueryLog]:
        init_db()
        with SessionLocal() as session:
            stmt = select(QueryLog).order_by(QueryLog.created_at.desc()).limit(limit)
            if user_id is not None:
                stmt = stmt.where(QueryLog.user_id == user_id)
            return list(session.scalars(stmt))

    def _run(self, index: str, body: dict) -> list[SearchHit]:
        response = self.es.search(index=index, body=body)
        results: list[SearchHit] = []
        for hit in response["hits"]["hits"]:
            src = hit["_source"]
            highlight = hit.get("highlight", {})
            snippet = " ".join(highlight.get("content", [])[:2]) or src.get("content", "")[:220]
            title = " ".join(highlight.get("title", [])[:1]) or src.get("title") or src.get("filename", "")
            results.append(
                SearchHit(
                    id=hit["_id"],
                    score=float(hit["_score"] or 0.0),
                    title=title,
                    url=src.get("url", ""),
                    snippet=snippet,
                    snapshot_path=src.get("snapshot_path", ""),
                    file_type=src.get("file_type", ""),
                )
            )
        return results

    def _personalize(self, hits: list[SearchHit], user_id: int | None) -> list[SearchHit]:
        if user_id is None:
            return hits
        init_db()
        with SessionLocal() as session:
            user = session.get(User, user_id)
            interests = [item for item in (user.interests.split(",") if user else []) if item]
        if not interests:
            return hits
        for hit in hits:
            haystack = f"{hit.title} {hit.snippet} {hit.url}".lower()
            bonus = 0.0
            for interest in interests:
                keywords = [interest, *INTEREST_KEYWORDS.get(interest, [])]
                matched = sum(1 for keyword in keywords if keyword.lower() in haystack)
                if matched:
                    bonus += 8.0 + matched * 1.5
            hit.score += bonus
        return sorted(hits, key=lambda item: item.score, reverse=True)

    def _log_query(self, query: str, query_type: str, user_id: int | None) -> None:
        init_db()
        with SessionLocal() as session:
            session.add(QueryLog(user_id=user_id, query=query, query_type=query_type))
            session.commit()
