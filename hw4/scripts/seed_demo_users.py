from __future__ import annotations

from sqlalchemy import select

from app.db.models import SessionLocal, User, init_db
from app.db.security import hash_password


DEMO_USERS = [
    ("教务演示", "123456", "教务,招生"),
    ("科研演示", "123456", "科研,讲座"),
]


def main() -> None:
    init_db()
    with SessionLocal() as session:
        for username, password, interests in DEMO_USERS:
            user = session.scalar(select(User).where(User.username == username))
            if user is None:
                user = User(username=username, password_hash=hash_password(password))
            user.interests = interests
            session.add(user)
            print(f"{username}: {interests}")
        session.commit()
    print("demo users ready, password=123456")


if __name__ == "__main__":
    main()
