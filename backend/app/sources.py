"""Job sources. Each collector returns candidate vacancies: {"source", "url", "hint"}.
Only sites whose robots.txt allows fetching are used (checked again on every request).
Add a new site by writing one function and listing it in COLLECTORS."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .fetcher import fetch_html

# Ranks we look for (deck ratings the candidate can do).
RANK_RE = re.compile(r"\b(bosun|boatswain|able[\s-]*seam[ae]n|deck\s*fitter|pumpman)\b", re.I)


def martide() -> list[dict]:
    pages = ["https://www.martide.com/en/jobs/bosun",
             "https://www.martide.com/en/jobs/able-seaman",
             "https://www.martide.com/en/jobs"] + \
            [f"https://www.martide.com/en/jobs/page/{n}" for n in range(2, 6)]
    found = {}
    for page in pages:
        try:
            html = fetch_html(page)
        except Exception:
            continue
        for m in re.finditer(r"(?:https://www\.martide\.com)?/en/jobs/([a-z0-9-]+-\d{6})\b", html):
            slug = m.group(1)
            hint = slug.rsplit("-", 1)[0].replace("-", " ")
            if RANK_RE.search(hint):
                found[slug] = {"source": "martide", "url": f"https://www.martide.com/en/jobs/{slug}", "hint": hint}
    return list(found.values())


def crewlinker() -> list[dict]:
    base = "https://www.crewlinker.com/job-openings"
    try:
        soup = BeautifulSoup(fetch_html(base), "html.parser")
    except Exception:
        return []
    found = {}
    for a in soup.select('a[href*="job-posting/"]'):
        text = " ".join(a.get_text(" ").split())
        if RANK_RE.search(text):
            url = urljoin(base, a["href"])
            found[url] = {"source": "crewlinker", "url": url, "hint": text}
    return list(found.values())


COLLECTORS = [martide, crewlinker]


def collect_all() -> list[dict]:
    out = []
    for fn in COLLECTORS:
        try:
            items = fn()
        except Exception as e:  # one broken site must not stop the run
            print(f"[{fn.__name__}] failed: {e}")
            items = []
        print(f"[{fn.__name__}] {len(items)} matching listings")
        out.extend(items)
    return out
