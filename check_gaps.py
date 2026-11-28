"""Find missing, outdated and untranslated Spanish help articles.

  python check_gaps.py --demo                 # bundled demo site, no internet
  python check_gaps.py --demo --lang es       # same, summary and CSV headers in Spanish
  python check_gaps.py --url https://help.yourcompany.com/en/ --i-own-this-site --max-pages 200

Run it only on a help center you own or are allowed to audit, and check the
site's terms first. It is read-only: GET requests, one per second at most.
"""

import argparse
import math
import re
import sys
import time
from pathlib import Path

import httpx

from demo_server import DemoServer
from gapcheck import crawler as crawl_mod
from gapcheck.compare import compare_all
from gapcheck.report import gaps_table, links_table, summary, t, write_table

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
# --contact goes into the User-Agent header: printable ASCII only (no accents,
# no line breaks that could inject headers), no parentheses or backslash that
# would end the UA comment early, and at most 100 characters.
CONTACT_RE = re.compile(r"[\x21-\x7e](?:[\x20-\x7e]{0,98}[\x21-\x7e])?")


def parse_args(argv):
    p = argparse.ArgumentParser(description="Find missing and outdated Spanish help articles.")
    p.add_argument("--demo", action="store_true", help="check the bundled demo site (default when no --url)")
    p.add_argument("--url", help="start URL of the English help center")
    p.add_argument("--i-own-this-site", action="store_true",
                   help="required for any --url that is not this computer")
    p.add_argument("--lang", choices=["en", "es"], default="en", help="summary and CSV header language")
    p.add_argument("--delay", type=float, default=crawl_mod.MIN_DELAY,
                   help="seconds between requests (minimum 1)")
    p.add_argument("--max-pages", type=int, default=crawl_mod.DEFAULT_MAX_PAGES,
                   help=f"page request cap (max {crawl_mod.HARD_MAX_PAGES})")
    p.add_argument("--grace-days", type=int, default=0,
                   help="days the Spanish page may lag before it counts as out of date")
    p.add_argument("--contact", help="email or URL added to the User-Agent")
    p.add_argument("--port", type=int, default=0, help="demo server port (default: any free port)")
    p.add_argument("--out", default="output", help="folder for the CSV files")
    return p.parse_args(argv)


def check_options(args):
    """Return (message key, params) for the first problem, or None. Runs before any network call."""
    if args.demo and args.url:
        return "demo_and_url", {}
    if not math.isfinite(args.delay) or args.delay > crawl_mod.MAX_DELAY:
        return "delay_out_of_range", {"delay": args.delay, "max": crawl_mod.MAX_DELAY}
    if args.delay < crawl_mod.MIN_DELAY:
        return "delay_too_low", {"delay": args.delay, "min": crawl_mod.MIN_DELAY}
    if not 1 <= args.max_pages <= crawl_mod.HARD_MAX_PAGES:
        return "max_pages_invalid", {"value": args.max_pages, "max": crawl_mod.HARD_MAX_PAGES}
    if args.grace_days < 0:
        return "grace_invalid", {}
    if args.contact is not None and (not CONTACT_RE.fullmatch(args.contact)
                                     or set("()\\") & set(args.contact)):
        return "contact_invalid", {}
    if args.url:
        try:
            url = httpx.URL(args.url)
        except httpx.InvalidURL:
            url = None
        if url is None or url.scheme not in ("http", "https") or not url.host:
            return "bad_url", {"url": args.url}
        # A deliberate extra step, not proof of ownership.
        if url.host not in LOCAL_HOSTS and not args.i_own_this_site:
            return "need_own_flag", {"host": url.host}
    return None


def start_problem(crawler):
    """(message key, params) when the start URL gave nothing to crawl, else None."""
    result = crawler.fetched.get(crawler.start_url)
    url = crawler.start_url
    if result is None:
        return None
    if result.skipped == "robots":
        return "why_start_blocked", {"url": url}
    if result.skipped:
        return "why_start_error", {"url": url, "reason": result.skipped}
    if result.status != 200:
        return "why_start_status", {"url": url, "code": result.status}
    if result.page is None:
        return "why_start_not_html", {"url": url}
    return None


def run(argv=None, transport=None, clock=time.monotonic, sleep=time.sleep):
    """Run the checker. Returns the exit code: 0 done; 2 not started, stopped by robots.txt,
    or the start URL itself was blocked or failed.

    transport, clock and sleep exist for tests (httpx.MockTransport, fake time).
    """
    args = parse_args(argv)
    lang = args.lang
    problem = check_options(args)
    if problem:
        print(t(lang, problem[0], **problem[1]), file=sys.stderr)
        return 2

    started = time.monotonic()
    server = None
    if args.url:
        start_url = args.url
    else:
        try:
            server = DemoServer(port=args.port).start()
        except OSError:
            print(t(lang, "port_busy", port=args.port), file=sys.stderr)
            return 2
        start_url = f"{server.url}/en/"
        print(t(lang, "demo_mode", url=start_url))
    ua = crawl_mod.user_agent(args.contact)
    print(t(lang, "start", url=start_url, ua=ua))
    try:
        with httpx.Client(transport=transport, timeout=crawl_mod.TIMEOUT, follow_redirects=False,
                          headers={"User-Agent": ua}) as client:
            crawler = crawl_mod.Crawler(start_url, client, args.delay, args.max_pages, clock, sleep)
            try:
                robots = crawler.load_robots()
            except crawl_mod.RobotsStop as stop:
                print(t(lang, stop.key, **stop.params), file=sys.stderr)
                return 2
            key = "robots_found" if robots == "found" else "robots_not_found"
            print(t(lang, key, code=crawler.robots_code, delay=crawler.limiter.delay))
            crawler.crawl()
            problem = start_problem(crawler)
            if not problem:
                rows, alt_issues = compare_all(crawler.english_articles(), crawler.get,
                                               args.grace_days)
    finally:
        if server:
            server.stop()

    if problem:
        print(t(lang, "requests", total=crawler.robots_requests + crawler.page_requests,
                robots=crawler.robots_requests, pages=crawler.page_requests, cap=args.max_pages))
        print(t(lang, "nothing_checked", why=t(lang, problem[0], **problem[1])), file=sys.stderr)
        return 2

    print(t(lang, "requests", total=crawler.robots_requests + crawler.page_requests,
            robots=crawler.robots_requests, pages=crawler.page_requests, cap=args.max_pages))
    if crawler.cap_reached:
        print(t(lang, "cap_reached", cap=args.max_pages))
    if crawler.bad_links:
        print(t(lang, "bad_links", n=crawler.bad_links))
    if not rows:
        # Nothing to put in a spreadsheet: say so last, write no files.
        print(t(lang, "nothing_checked", why=t(lang, "why_no_articles")))
        return 0

    issues = crawler.link_issues() + alt_issues
    out = Path(args.out)
    gaps_path, links_path = out / "translation_gaps.csv", out / "link_issues.csv"
    # Build both tables before writing either, so an error leaves no half-written CSV.
    tables = gaps_table(rows, lang), links_table(issues, lang)
    write_table(gaps_path, tables[0])
    write_table(links_path, tables[1])
    print(summary(lang, rows, issues, len(crawler.external), gaps_path.as_posix(), links_path.as_posix()))
    print(t(lang, "finished", seconds=time.monotonic() - started))
    return 0


def main():
    # Windows consoles default to a legacy code page; this keeps accents and ñ readable.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(run())


if __name__ == "__main__":
    main()
