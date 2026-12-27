from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

UA = "MaritimeJobHelper/0.1 (personal job search)"


def allowed_by_robots(url: str) -> bool:
    p = urlparse(url)
    rp = RobotFileParser()
    try:
        r = httpx.get(f"{p.scheme}://{p.netloc}/robots.txt", headers={"User-Agent": UA}, timeout=10)
        if r.status_code >= 400:
            return True
        rp.parse(r.text.splitlines())
        return rp.can_fetch(UA, url)
    except httpx.HTTPError:
        return True


def fetch_html(url: str) -> str:
    if not allowed_by_robots(url):
        raise PermissionError("This site's robots.txt does not allow automated fetching. Paste the text instead.")
    r = httpx.get(url, headers={"User-Agent": UA}, timeout=30, follow_redirects=True)
    r.raise_for_status()
    return r.text


def fetch_text(url: str) -> str:
    soup = BeautifulSoup(fetch_html(url), "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    return " ".join(soup.get_text(" ").split())
