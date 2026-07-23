from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


DOC_EXTENSIONS = (".pdf", ".doc", ".docx", ".xls", ".xlsx")


@dataclass
class ParsedPage:
    title: str
    content: str
    links: list[str]
    document_links: list[str]


def parse_html(html: str, base_url: str) -> ParsedPage:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()

    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    text = soup.get_text("\n", strip=True)
    text = re.sub(r"\n{2,}", "\n", text)

    links: list[str] = []
    docs: list[str] = []
    for a in soup.find_all("a", href=True):
        href = urljoin(base_url, a["href"].strip())
        parsed = urlparse(href)
        if parsed.scheme not in {"http", "https"}:
            continue
        clean = parsed._replace(fragment="").geturl()
        if clean.lower().split("?", 1)[0].endswith(DOC_EXTENSIONS):
            docs.append(clean)
        else:
            links.append(clean)

    return ParsedPage(title=title, content=text, links=sorted(set(links)), document_links=sorted(set(docs)))


def host_of(url: str) -> str:
    return urlparse(url).netloc.lower()


def is_allowed(url: str, allowed_domains: tuple[str, ...]) -> bool:
    host = host_of(url)
    return any(host == domain or host.endswith(f".{domain}") for domain in allowed_domains)
