from __future__ import annotations

from collections import Counter

from sqlalchemy import select

from app.db.models import QueryLog, SessionLocal, User, init_db


RECOMMENDATION_SEEDS = {
    "新闻": ["南开新闻", "要闻", "媒体南开"],
    "教务": ["教务通知", "课程", "考试安排"],
    "科研": ["科研项目", "学术论文", "基金"],
    "招生": ["招生", "复试", "录取"],
    "学院": ["学院", "专业", "师资"],
    "讲座": ["讲座", "学术报告", "论坛"],
    "就业": ["就业", "招聘", "宣讲会"],
}


def suggest_queries(prefix: str, user_id: int | None = None, limit: int = 8) -> list[str]:
    init_db()
    with SessionLocal() as session:
        if user_id is not None:
            user = session.get(User, user_id)
            user_stmt = select(QueryLog.query).where(QueryLog.user_id == user_id)
            if prefix:
                user_stmt = user_stmt.where(QueryLog.query.like(f"{prefix}%"))
            rows = [row[0] for row in session.execute(user_stmt).all()]
            interests = [item for item in (user.interests.split(",") if user and user.interests else []) if item]
            interest_suggestions = []
            for interest in interests:
                interest_suggestions.extend(RECOMMENDATION_SEEDS.get(interest, [interest]))
            if prefix:
                interests = [item for item in interests if item.startswith(prefix)]
                interest_suggestions = [item for item in interest_suggestions if item.startswith(prefix)]
            return _rank_unique(interest_suggestions + rows + interests, limit)

        stmt = select(QueryLog.query).where(QueryLog.user_id.is_(None))
        if prefix:
            stmt = stmt.where(QueryLog.query.like(f"{prefix}%"))
        rows = [row[0] for row in session.execute(stmt).all()]
        if not rows:
            fallback_stmt = select(QueryLog.query)
            if prefix:
                fallback_stmt = fallback_stmt.where(QueryLog.query.like(f"{prefix}%"))
            rows = [row[0] for row in session.execute(fallback_stmt).all()]
    return _rank_unique(rows, limit)


def _rank_unique(items: list[str], limit: int) -> list[str]:
    counts = Counter(item for item in items if item)
    ranked: list[str] = []
    for item, _ in counts.most_common():
        if item not in ranked:
            ranked.append(item)
        if len(ranked) >= limit:
            break
    return ranked
