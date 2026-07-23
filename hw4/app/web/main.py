from __future__ import annotations

from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BASE_DIR, INTERESTS, SNAPSHOT_DIR, ensure_dirs
from app.db.models import User, get_session, init_db
from app.db.security import hash_password, verify_password
from app.recommend import suggest_queries
from app.search import SearchService

app = FastAPI(title="NKU Web Search Engine")
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "web" / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "web" / "static")), name="static")


@app.on_event("startup")
def startup() -> None:
    ensure_dirs()
    init_db()


def current_user(request: Request, session: Session) -> User | None:
    user_id = request.cookies.get("user_id")
    if user_id:
        try:
            return session.get(User, int(user_id))
        except ValueError:
            return None
    username = request.cookies.get("username")
    if not username:
        return None
    return session.scalar(select(User).where(User.username == username))


@app.get("/", response_class=HTMLResponse)
def home(request: Request, error: str = "", session: Session = Depends(get_session)) -> HTMLResponse:
    user = current_user(request, session)
    suggestions = suggest_queries("", user.id if user else None)
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "user": user,
            "interests": INTERESTS,
            "suggestions": suggestions,
            "suggestion_label": "个性化推荐" if user else "热门推荐",
            "error": error,
        },
    )


@app.post("/register")
def register(
    username: str = Form(...),
    password: str = Form(...),
    interests: list[str] = Form(default=[]),
    session: Session = Depends(get_session),
):
    if session.scalar(select(User).where(User.username == username)):
        return RedirectResponse("/?error=用户名已存在", status_code=303)
    user = User(username=username, password_hash=hash_password(password), interests=",".join(interests))
    session.add(user)
    session.commit()
    session.refresh(user)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("user_id", str(user.id), httponly=True)
    response.delete_cookie("username")
    return response


@app.post("/login")
def login(username: str = Form(...), password: str = Form(...), session: Session = Depends(get_session)):
    user = session.scalar(select(User).where(User.username == username))
    if not user or not verify_password(password, user.password_hash):
        return RedirectResponse("/?error=用户名或密码错误", status_code=303)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("user_id", str(user.id), httponly=True)
    response.delete_cookie("username")
    return response


@app.get("/logout")
def logout():
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("user_id")
    response.delete_cookie("username")
    return response


@app.get("/search", response_class=HTMLResponse)
def search(
    request: Request,
    q: str,
    mode: str = "site",
    session: Session = Depends(get_session),
) -> HTMLResponse:
    user = current_user(request, session)
    service = SearchService()
    user_id = user.id if user else None
    try:
        if mode == "phrase":
            results = service.phrase_search(q, user_id=user_id)
        elif mode == "wildcard":
            results = service.wildcard_search(q, user_id=user_id)
        elif mode == "document":
            results = service.document_search(q, user_id=user_id)
        else:
            results = service.search_pages(q, user_id=user_id)
        error = ""
    except Exception as exc:
        results = []
        error = f"搜索服务暂不可用：{exc}"
    return templates.TemplateResponse(
        "results.html",
        {"request": request, "q": q, "mode": mode, "results": results, "user": user, "error": error},
    )


@app.get("/history", response_class=HTMLResponse)
def history(request: Request, session: Session = Depends(get_session)) -> HTMLResponse:
    user = current_user(request, session)
    service = SearchService()
    logs = service.query_history(user.id if user else None)
    return templates.TemplateResponse("history.html", {"request": request, "logs": logs, "user": user})


@app.get("/suggest")
def suggest(q: str = "", request: Request = None, session: Session = Depends(get_session)):
    user = current_user(request, session) if request else None
    return {"suggestions": suggest_queries(q, user.id if user else None)}


@app.get("/favicon.ico")
def favicon():
    return HTMLResponse(status_code=204)


@app.get("/snapshot/{name}", response_class=HTMLResponse)
def snapshot(name: str) -> HTMLResponse:
    path = (SNAPSHOT_DIR / name).resolve()
    snapshot_root = SNAPSHOT_DIR.resolve()
    if not path.exists() or path.parent != snapshot_root:
        raise HTTPException(status_code=404, detail="快照不存在")
    return HTMLResponse(path.read_text(encoding="utf-8", errors="ignore"))
