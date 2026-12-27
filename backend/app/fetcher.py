import re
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


EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}", re.I)


def page_emails(html: str, url: str) -> list[str]:
    """Emails written anywhere in the page (some sites keep them in attributes, not visible text).
    The job site's own addresses are dropped."""
    site = urlparse(url).netloc.removeprefix("www.")
    out = []
    for e in EMAIL_RE.findall(html):
        e = e.lower()
        if e.endswith(("." + site, "@" + site)) or e.endswith((".png", ".jpg", ".webp", ".svg")):
            continue
        if e not in out:
            out.append(e)
    return out


def fetch_text(url: str) -> str:
    html = fetch_html(url)
    emails = page_emails(html, url)
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ").split())
    if emails:
        text += "\n\nApplication / contact emails found on this page: " + ", ".join(emails)
    return text
