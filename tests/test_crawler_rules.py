"""Crawler rules besides robots.txt: rate limit, User-Agent, same site, page cap,
--i-own-this-site, GET only.

Network: only the local demo server on 127.0.0.1 and httpx.MockTransport.
Hosts ending in .test are a reserved name that never resolves; they are only
ever answered by MockTransport.
"""

import time

import httpx
import pytest

import check_gaps
from conftest import BASE, HTML, ROBOTS, TEXT, FakeClock, MockSite, html_page, make_crawler, run_cli
from gapcheck import crawler as crawl_mod
from gapcheck.crawler import RateLimiter, same_site


# -- rate limit -------------------------------------------------------------

def test_rate_limiter_with_fake_clock():
    clock = FakeClock()
    limiter = RateLimiter(1.0, clock, clock.sleep)
    starts, ends = [], []
    for extra in [0, 0.3, 0, 2.5, 0.99]:
        clock.now += extra          # time the caller spends between requests
        limiter.wait()
        starts.append(clock())
        clock.now += 0.4            # the request itself takes time
        limiter.done()
        ends.append(clock())
    # Measured from the end of one request to the start of the next.
    assert all(start - end >= 1.0 for end, start in zip(ends, starts[1:]))


def test_every_request_is_rate_limited_including_robots_and_redirect_hops():
    clock = FakeClock()
    index = html_page('<a href="/en/old/">old</a> <a href="/en/b/">b</a>')
    site = MockSite({ROBOTS: (200, TEXT, "User-agent: *\nAllow: /\n"),
                     BASE + "/en/": (200, HTML, index),
                     BASE + "/en/old/": (301, {"location": "/en/mid/"}, ""),
                     BASE + "/en/mid/": (302, {"location": "/en/new/"}, ""),
                     BASE + "/en/new/": (200, HTML, html_page("new"))}, clock)
    crawler = make_crawler(site, BASE + "/en/", clock)
    crawler.load_robots()
    crawler.crawl()
    times = [t for _, _, t in site.requests]
    assert len(times) == 6
    assert all(b - a >= 1.0 for a, b in zip(times, times[1:]))


def test_delay_can_only_go_up():
    assert RateLimiter(0.2).delay == 1.0
    assert RateLimiter(2.5).delay == 2.5


@pytest.mark.parametrize("lang, expected", [
    ("en", "--delay 0.2 is too low"),
    ("es", "--delay 0.2 es demasiado bajo"),
])
def test_delay_below_one_second_is_rejected(lang, expected, monkeypatch, capsys):
    monkeypatch.setattr(check_gaps, "DemoServer", None)   # would fail if it got that far
    assert check_gaps.run(["--demo", "--delay", "0.2", "--lang", lang]) == 2
    assert expected in capsys.readouterr().err


@pytest.mark.slow
def test_real_time_three_requests_take_at_least_two_seconds(demo_server):
    client = httpx.Client(follow_redirects=False, headers={"User-Agent": crawl_mod.user_agent()})
    crawler = crawl_mod.Crawler(demo_server.url + "/en/", client)   # real clock and sleep
    started = time.monotonic()
    crawler.load_robots()
    crawler.get(demo_server.url + "/en/")
    crawler.get(demo_server.url + "/es/")
    elapsed = time.monotonic() - started
    client.close()
    assert len(demo_server.log) == 3
    assert elapsed >= 2.0
    # What the server saw: every gap between two requests is at least 1 second.
    seen = [entry["time"] for entry in demo_server.log]
    assert min(b - a for a, b in zip(seen, seen[1:])) >= 1.0


# -- User-Agent -------------------------------------------------------------

def test_user_agent_in_server_log_matches_exactly(demo_server, no_wait, tmp_path):
    check_gaps.run(["--url", demo_server.url + "/en/", "--max-pages", "3", "--out", str(tmp_path)],
                   sleep=no_wait)
    expected = ("translation-gap-checker/0.1 (+https://github.com/RawBud11/"
                "bilingual-translation-gap-checker; run by site owner)")
    assert {e["user_agent"] for e in demo_server.log} == {expected}


def test_contact_is_added_to_user_agent(demo_server, no_wait, tmp_path):
    check_gaps.run(["--url", demo_server.url + "/en/", "--max-pages", "1", "--contact",
                    "web-team@example.com", "--out", str(tmp_path)], sleep=no_wait)
    agents = {e["user_agent"] for e in demo_server.log}
    assert agents == {crawl_mod.user_agent("web-team@example.com")}
    assert agents.pop().endswith("; run by site owner; contact: web-team@example.com)")


# -- same site --------------------------------------------------------------

def test_same_site_rule():
    start = "http://help.puentara.test/en/"
    assert same_site("http://help.puentara.test/es/x/", start)
    assert same_site("http://HELP.puentara.test:80/x", start)
    assert not same_site("http://www.help.puentara.test/x", start)
    assert not same_site("http://help.puentara.test:8080/x", start)
    assert not same_site("https://help.puentara.test/x", start)
    assert not same_site("http://es.help.puentara.test/x", start)


def test_off_site_links_and_redirects_are_never_requested():
    start = "http://help.puentara.test/en/"
    links = ["http://help.puentara.test:8080/en/a/", "http://www.help.puentara.test/en/a/",
             "http://es.help.puentara.test/a/", "https://help.puentara.test/en/a/",
             "https://example.com/", "/en/moved/", "/en/ok/", "mailto:help@example.com"]
    body = " ".join(f'<a href="{u}">x</a>' for u in links)
    site = MockSite({"http://help.puentara.test/robots.txt": (404, TEXT, ""),
                     start: (200, HTML, html_page(body)),
                     "http://help.puentara.test/en/moved/": (301, {"location": "https://example.com/new"}, ""),
                     "http://help.puentara.test/en/ok/": (200, HTML, html_page("ok"))})
    crawler = make_crawler(site, start)
    crawler.load_robots()
    crawler.crawl()
    assert all(u.startswith("http://help.puentara.test/") for u in site.urls())
    assert len(crawler.external) == 5
    assert crawler.fetched["http://help.puentara.test/en/moved/"].skipped == "redirect_offsite"


def test_page_redirects_stop_after_5_hops():
    routes = {f"{BASE}/en/r{i}/": (301, {"location": f"/en/r{i + 1}/"}, "") for i in range(10)}
    routes[ROBOTS] = (404, TEXT, "")
    site = MockSite(routes)
    crawler = make_crawler(site, BASE + "/en/r0/")
    crawler.load_robots()
    result = crawler.get(BASE + "/en/r0/")
    assert result.skipped == "too_many_redirects"
    assert crawler.page_requests == 6


# -- page cap ---------------------------------------------------------------

def test_page_cap_limits_page_requests():
    body = " ".join(f'<a href="/en/p{i}/">p{i}</a>' for i in range(20))
    routes = {f"{BASE}/en/p{i}/": (200, HTML, html_page(f"page {i}")) for i in range(20)}
    routes.update({ROBOTS: (404, TEXT, ""), BASE + "/en/": (200, HTML, html_page(body))})
    site = MockSite(routes)
    crawler = make_crawler(site, BASE + "/en/", max_pages=5)
    crawler.load_robots()
    crawler.crawl()
    assert crawler.page_requests == 5
    assert len([u for u in site.urls() if u != ROBOTS]) == 5
    assert crawler.cap_reached


def test_page_cap_message_on_demo(demo_server, no_wait, tmp_path, capsys):
    check_gaps.run(["--url", demo_server.url + "/en/", "--max-pages", "5", "--out", str(tmp_path)],
                   sleep=no_wait)
    assert len([e for e in demo_server.log if e["path"] != "/robots.txt"]) <= 5
    assert "Page cap of 5 reached" in capsys.readouterr().out


@pytest.mark.parametrize("value", ["0", "1001"])
def test_page_cap_outside_1_to_1000_is_rejected(value, capsys):
    assert check_gaps.run(["--demo", "--max-pages", value]) == 2
    assert "between 1 and 1000" in capsys.readouterr().err


# -- default target and --i-own-this-site -----------------------------------

@pytest.mark.parametrize("lang, expected", [
    ("en", "Add --i-own-this-site to confirm you own this help center"),
    ("es", "Agrega --i-own-this-site para confirmar que el centro de ayuda es tuyo"),
])
def test_non_local_url_needs_i_own_this_site(lang, expected, monkeypatch, capsys):
    def no_network(*args, **kwargs):
        raise AssertionError("httpx was called before the ownership check")
    monkeypatch.setattr(check_gaps.httpx, "Client", no_network)
    monkeypatch.setattr(check_gaps, "DemoServer", no_network)
    assert check_gaps.run(["--url", "https://help.puentara.test/en/", "--lang", lang]) == 2
    err = capsys.readouterr().err
    assert expected in err
    assert "help.puentara.test" in err


def test_i_own_this_site_unlocks_a_non_local_url(tmp_path):
    start = "https://help.puentara.test/en/"
    site = MockSite({"https://help.puentara.test/robots.txt": (404, TEXT, ""),
                     start: (200, HTML, html_page("hello"))})
    assert run_cli(["--url", start, "--i-own-this-site"], site, tmp_path) == 0
    assert site.urls() == ["https://help.puentara.test/robots.txt", start]


def test_no_url_means_demo_mode(monkeypatch, no_wait, tmp_path, capsys):
    assert check_gaps.run(["--max-pages", "2", "--out", str(tmp_path)], sleep=no_wait) == 0
    assert "Demo mode:" in capsys.readouterr().out


# -- read only --------------------------------------------------------------

def test_every_request_is_a_get(demo_server, no_wait, tmp_path):
    check_gaps.run(["--url", demo_server.url + "/en/", "--out", str(tmp_path)], sleep=no_wait)
    assert len(demo_server.log) > 10
    assert {e["method"] for e in demo_server.log} == {"GET"}


def test_busy_demo_port_gives_a_clear_message(demo_server, capsys):
    assert check_gaps.run(["--demo", "--port", str(demo_server.port)]) == 2
    assert f"port {demo_server.port} is already in use" in capsys.readouterr().err
