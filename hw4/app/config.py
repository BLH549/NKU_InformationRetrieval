from __future__ import annotations

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
RAW_PAGE_DIR = DATA_DIR / "raw_pages"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
DOC_DIR = DATA_DIR / "docs"
DB_PATH = DATA_DIR / "hw4.db"

ELASTICSEARCH_URL = "http://localhost:9200"
PAGE_INDEX = "nku_pages"
DOC_INDEX = "nku_docs"

USER_AGENT = "NKU-IR-HW4-SearchBot/0.1 (+student project; polite crawler)"
SAVE_RAW_HTML = False
MAX_DOC_SIZE_MB = 20
MAX_DOC_TOTAL_GB = 5
DEFAULT_SEEDS = [
    "https://news.nankai.edu.cn/",
    "https://www.nankai.edu.cn/",
    "https://jwc.nankai.edu.cn/",
    "https://cs.nankai.edu.cn/",
    "https://graduate.nankai.edu.cn/",
    "https://yzb.nankai.edu.cn/",
    "https://zsb.nankai.edu.cn/",
    "https://career.nankai.edu.cn/",
    "https://lib.nankai.edu.cn/",
    "https://rsc.nankai.edu.cn/",
    "https://xs.nankai.edu.cn/",
    "https://xxgk.nankai.edu.cn/",
    "https://weekly.nankai.edu.cn/",
    "https://nkuaa.nankai.edu.cn/",
    "https://international.nankai.edu.cn/",
    "https://en.nankai.edu.cn/",
]

ALLOWED_DOMAINS = (
    "nankai.edu.cn",
)

INTERESTS = ["新闻", "教务", "科研", "招生", "学院", "讲座", "就业"]


def ensure_dirs() -> None:
    for path in (DATA_DIR, RAW_PAGE_DIR, SNAPSHOT_DIR, DOC_DIR):
        path.mkdir(parents=True, exist_ok=True)
