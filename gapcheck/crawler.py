"""A small, polite, read-only crawler for one help center.

Rules it always follows (each one has a test):
- reads robots.txt first and stops if the site will not show its rules;
- waits at least 1 second between any two requests (robots.txt and redirect hops too);
- sends a clear User-Agent;
- stays on the start URL's site (same scheme, host and port);
- follows redirects by hand, at most 5 hops, never to another site;
- stops at the page cap;
- only sends GET. It never submits forms or logs in.
"""

import time
from collections import deque
from dataclasses import dataclass, field
from urllib.parse import urljoin

import httpx

from gapcheck.pages import parse_page
from gapcheck.robots import parse_robots

UA_TOKEN = "translation-gap-checker"
VERSION = "0.1"
# Site owners use this to see who is crawling and why.
REPO_URL = "https://github.com/RawBud11/bilingual-translation-gap-checker"
MIN_DELAY = 1.0
MAX_DELAY = 60.0
DEFAULT_MAX_PAGES = 100
HARD_MAX_PAGES = 1000
MAX_REDIRECTS = 5
TIMEOUT = httpx.Timeout(10.0)
REDIRECT_CODES = {301, 302, 303, 307, 308}


def user_agent(contact=None):
    extra = f"; contact: {contact}" if contact else ""
    return f"{UA_TOKEN}/{VERSION} (+{REPO_URL}; run by site owner{extra})"


def site_of(url):
    """(scheme, host, port). www.example.com and example.com are different sites on purpose."""
    u = httpx.URL(url)
    default = 443 if u.scheme == "https" else 80
    return u.scheme, u.host.lower(), u.port or default


def same_site(url, start_url):
    try:
        return site_of(url) == site_of(start_url)
    except httpx.InvalidURL:   # a malformed address is never "our site"
        return False


def join(base, location):
    """Resolve a redirect Location header. None when it is malformed."""
    try:
        return urljoin(base, location)
    except ValueError:
        return None


class RateLimiter:
    """Makes sure at least `delay` seconds pass between two requests.

    clock and sleep can be swapped for fakes in tests, so the suite stays fast
    while still proving every gap is >= the delay.
    """

    def __init__(self, delay=MIN_DELAY, clock=time.monotonic, sleep=time.sleep):
        # Written this way (not max()) so a NaN delay falls back to MIN_DELAY.
        self.delay = delay if delay >= MIN_DELAY else MIN_DELAY
        self.clock, self.sleep = clock, sleep
        self.last = None

    def wait(self):
        """Call before a request: sleeps until `delay` has passed since the last one ended."""
        if self.last is not None:
            gap = self.clock() - self.last
            if gap < self.delay:
                self.sleep(self.delay - gap)

    def done(self):
        """Call after a request returns (or fails). The next gap is measured from here,
        so the server never sees two requests closer than `delay`."""
        self.last = self.clock()


class RobotsStop(Exception):
    """robots.txt says (or implies) we must not crawl. key is a message key in report.py."""

    def __init__(self, key, **params):
        super().__init__(key)
        self.key, self.params = key, params


@dataclass
class Fetch:
    url: str
    status: int | None = None
    final_url: str = ""
    hops: list = field(default_factory=list)   # [(from_url, status, to_url)]
    page: object = None                        # pages.Page for a 200 HTML answer
    skipped: str = ""      # why it was not fetched: robots, offsite, cap, redirect_offsite,
                           # too_many_redirects, error
    error: str = ""


class Crawler:
    def __init__(self, start_url, client, delay=MIN_DELAY, max_pages=DEFAULT_MAX_PAGES,
                 clock=time.monotonic, sleep=time.sleep):
        self.start_url = start_url
        self.client = client
        self.limiter = RateLimiter(delay, clock, sleep)
        self.max_pages = max_pages
        self.robots = None            # robots.RobotsRules, or None = no rules (robots.txt 404)
        self.robots_code = None
        self.robots_requests = 0
        self.page_requests = 0
        self.cap_reached = False
        self.fetched = {}             # url -> Fetch
        self.link_sources = {}        # same-site link -> pages that link to it
        self.robots_skipped = []      # (source page, link) never requested
        self.external = set()         # off-site links: counted, never requested
        self.bad_links = 0            # malformed hrefs: counted, never requested

    def _get(self, url):
        """The only place that touches the network: rate-limited GET."""
        self.limiter.wait()
        try:
            return self.client.get(url)
        finally:
            self.limiter.done()

    # -- robots.txt -------------------------------------------------------
    def load_robots(self):
        u = httpx.URL(self.start_url)
        url = str(u.copy_with(path="/robots.txt", query=None, fragment=None))
        for hop in range(MAX_REDIRECTS + 1):
            self.robots_requests += 1
            try:
                resp = self._get(url)
            except httpx.TimeoutException:
                raise RobotsStop("robots_timeout", url=url)
            except httpx.HTTPError as exc:
                raise RobotsStop("robots_unreachable", url=url, detail=type(exc).__name__)
            location = resp.headers.get("location")
            if resp.status_code in REDIRECT_CODES and location:
                target = join(url, location)
                if not target or not same_site(target, self.start_url):
                    raise RobotsStop("robots_offsite_redirect", url=target or location)
                if hop == MAX_REDIRECTS:
                    raise RobotsStop("robots_too_many_redirects", max=MAX_REDIRECTS)
                url = target
                continue
            break
        code = self.robots_code = resp.status_code
        if 200 <= code < 300:
            self.robots = parse_robots(resp.text, UA_TOKEN)
            crawl_delay = self.robots.crawl_delay
            if crawl_delay is not None and crawl_delay > self.limiter.delay:
                self.limiter.delay = crawl_delay
            return "found"
        # Stricter than RFC 9309 on purpose: if the site hides its rules, we do not crawl.
        if code in (401, 403):
            raise RobotsStop("robots_forbidden", code=code)
        if code == 429:   # "too many requests": back off like a server error
            raise RobotsStop("robots_rate_limited", code=code)
        if 400 <= code < 500:
            return "not_found"   # no rules published: crawl with our own limits
        raise RobotsStop("robots_server_error", code=code)

    def allowed(self, url):
        if self.robots is None:
            return True
        return self.robots.allowed(url)

    # -- pages ------------------------------------------------------------
    def get(self, url):
        """Fetch one same-site URL (once), following up to 5 same-site redirects."""
        if url in self.fetched:
            return self.fetched[url]
        result = self.fetched[url] = Fetch(url)
        if not same_site(url, self.start_url):
            result.skipped = "offsite"
            return result
        if not self.allowed(url):
            result.skipped = "robots"
            return result
        current = url
        for hop in range(MAX_REDIRECTS + 1):
            known = self.fetched.get(current) if hop else None
            if known and known.status:   # redirect target already fetched: reuse it
                result.status, result.final_url, result.page = known.status, known.final_url, known.page
                return result
            if self.page_requests >= self.max_pages:
                result.skipped, self.cap_reached = "cap", True
                return result
            self.page_requests += 1
            try:
                resp = self._get(current)
            except httpx.HTTPError as exc:
                result.skipped, result.error = "error", type(exc).__name__
                return result
            location = resp.headers.get("location")
            if resp.status_code in REDIRECT_CODES and location:
                target = join(current, location)
                if not target:
                    result.skipped, result.error = "error", "bad Location header"
                    return result
                result.hops.append((current, resp.status_code, target))
                result.final_url = target
                if not same_site(target, self.start_url):
                    result.skipped = "redirect_offsite"
                elif not self.allowed(target):
                    result.skipped = "robots"
                elif hop == MAX_REDIRECTS:
                    result.skipped = "too_many_redirects"
                else:
                    current = target
                    continue
                return result
            result.status, result.final_url = resp.status_code, current
            if resp.status_code == 200 and "html" in resp.headers.get("content-type", ""):
                result.page = parse_page(current, resp.text, resp.headers)
            if hop:   # remember the redirect target too, so it is never requested twice
                self.fetched.setdefault(current, Fetch(current, result.status, current, page=result.page))
            return result
        return result

    def crawl(self):
        """Breadth-first crawl of same-site links from the start URL."""
        queue, seen = deque([self.start_url]), {self.start_url}
        while queue:
            url = queue.popleft()
            result = self.get(url)
            if result.skipped == "cap":
                break
            if not result.page:
                continue
            self.bad_links += result.page.bad_links
            for link in result.page.links:
                if not same_site(link, self.start_url):
                    self.external.add(link)
                elif not self.allowed(link):
                    if (url, link) not in self.robots_skipped:
                        self.robots_skipped.append((url, link))
                else:
                    self.link_sources.setdefault(link, []).append(url)
                    if link not in seen:
                        seen.add(link)
                        queue.append(link)

    def english_articles(self):
        """English article pages in crawl order, once each (a redirect can reach one twice)."""
        found = {}
        for result in self.fetched.values():
            page = result.page
            if page and page.is_article and page.lang == "en" and page.url not in found:
                found[page.url] = page
        return list(found.values())

    def link_issues(self):
        """Rows for link_issues.csv: robots-skipped, redirected and broken same-site links."""
        rows = [{"issue": "robots_skipped", "source": src, "link": link, "code": "",
                 "redirect_to": "", "note": ("note_robots_skipped", {})}
                for src, link in self.robots_skipped]
        for link, sources in self.link_sources.items():
            result = self.fetched.get(link)
            if not result:
                continue   # never reached because of the page cap
            for src in sources:
                base = {"source": src, "link": link, "code": "", "redirect_to": ""}
                if result.hops:
                    rows.append({**base, "issue": "redirect", "code": result.hops[0][1],
                                 "redirect_to": result.final_url, "note": ("note_redirect", {})})
                if result.status and result.status >= 400:
                    rows.append({**base, "issue": "broken_link", "code": result.status,
                                 "note": ("note_broken", {})})
                elif result.skipped in ("error", "redirect_offsite", "too_many_redirects"):
                    rows.append({**base, "issue": "broken_link",
                                 "note": ("note_fetch_problem", {"reason": result.skipped})})
        return rows
