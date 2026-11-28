"""Read the facts the checker needs from one HTML page.

Everything here works on a string of HTML, so it is easy to test without a
network: language, title, category, Spanish/English alternates, the
"last updated" date and where it came from, links, and the main text.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urldefrag

import httpx
from bs4 import BeautifulSoup


@dataclass
class Page:
    url: str
    lang: str                      # "en", "es" or "" when unknown
    title: str
    category: str                  # shared category code, or "unknown"
    is_article: bool
    hreflang: dict = field(default_factory=dict)   # from <link rel=alternate hreflang>
    switcher: dict = field(default_factory=dict)   # from <a hreflang> (language switcher)
    modified: date | None = None
    date_source: str = ""          # "meta", "time", "http" or ""
    links: list = field(default_factory=list)      # absolute http(s) URLs from <a href>
    text: str = ""
    bad_links: int = 0             # hrefs too malformed to resolve (skipped, counted)


def lang_code(value):
    """'es-419' -> 'es', 'EN_us' -> 'en'. Empty when missing."""
    return re.split(r"[-_]", (value or "").strip().lower())[0]


def lang_from_url(url):
    match = re.search(r"/(en|es)(/|$)", url)
    return match.group(1) if match else ""


def _utc_date(moment):
    """Aware datetimes are compared in UTC, so 01:00+00:00 and 20:00-05:00 the day before match."""
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc)
    return moment.date()


def absolute_url(base, href):
    """href resolved against base, without #fragment. None if the href is malformed."""
    try:
        url = urldefrag(urljoin(base, href.strip()))[0]
        httpx.URL(url)   # the crawler parses it later; reject what it can't parse now
    except (ValueError, httpx.InvalidURL):
        return None
    return url


def parse_date(value):
    """ISO date or datetime string -> date. Returns None instead of guessing."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        return _utc_date(datetime.fromisoformat(value.replace("Z", "+00:00")))
    except ValueError:
        pass
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def find_date(soup, headers):
    """First match wins: article:modified_time meta, <time itemprop=dateModified>, Last-Modified."""
    meta = soup.find("meta", attrs={"property": "article:modified_time"})
    if meta and parse_date(meta.get("content")):
        return parse_date(meta.get("content")), "meta"
    tag = soup.find("time", attrs={"itemprop": "dateModified"})
    if tag and parse_date(tag.get("datetime")):
        return parse_date(tag.get("datetime")), "time"
    header = (headers or {}).get("last-modified") or (headers or {}).get("Last-Modified")
    if header:
        try:
            return _utc_date(parsedate_to_datetime(header)), "http"
        except (TypeError, ValueError):
            pass
    return None, ""


def _alternates(tags, base_url):
    """{lang: absolute URL} for tags with hreflang. The first one per language wins."""
    found = {}
    for tag in tags:
        code = lang_code(tag.get("hreflang"))
        url = absolute_url(base_url, tag.get("href") or "")
        if code in ("en", "es") and tag.get("href") and url and code not in found:
            found[code] = url
    return found


def parse_page(url, html, headers=None):
    soup = BeautifulSoup(html, "html.parser")
    html_tag = soup.find("html")
    lang = lang_code(html_tag.get("lang") if html_tag else "") or lang_from_url(url)
    title_tag = soup.find("h1") or soup.find("title")
    title = title_tag.get_text(" ", strip=True) if title_tag else ""
    category_tag = soup.find("meta", attrs={"name": "category"})
    category = (category_tag.get("content") or "").strip() if category_tag else ""
    links_in_head = [t for t in soup.find_all("link", hreflang=True)
                     if "alternate" in (t.get("rel") or [])]
    modified, date_source = find_date(soup, headers)

    links, bad_links = [], 0
    for a in soup.find_all("a", href=True):
        absolute = absolute_url(url, a["href"])
        if absolute is None:
            bad_links += 1
            continue
        # mailto:, tel:, javascript: and friends are not pages.
        if absolute.startswith(("http://", "https://")) and absolute not in links:
            links.append(absolute)

    # Main text = the <article> (or <main>), so menus and footers in the other
    # language do not change the language guess.
    main = soup.find("article") or soup.find("main") or soup.body or soup
    return Page(
        url=url,
        lang=lang,
        title=title,
        category=category or "unknown",
        is_article=soup.find("article") is not None,
        hreflang=_alternates(links_in_head, url),
        switcher=_alternates(soup.find_all("a", hreflang=True), url),
        modified=modified,
        date_source=date_source,
        links=links,
        text=main.get_text(" ", strip=True),
        bad_links=bad_links,
    )
