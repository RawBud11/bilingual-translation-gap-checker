"""robots.txt rules: 200, 404/410, 401/403, 5xx, timeout, connection error, redirects.

Network: only the local demo server on 127.0.0.1 and httpx.MockTransport.
"""

import httpx
import pytest

import check_gaps
from conftest import BASE, HTML, ROBOTS, TEXT, FakeClock, MockSite, html_page, make_crawler, run_cli
from demo_server import DemoServer
from gapcheck.crawler import RobotsStop


# -- robots.txt 200 ---------------------------------------------------------

def test_disallowed_demo_page_is_never_requested(demo_server, no_wait, tmp_path):
    assert check_gaps.run(["--url", demo_server.url + "/en/", "--out", str(tmp_path)], sleep=no_wait) == 0
    paths = [entry["path"] for entry in demo_server.log]
    assert paths[0] == "/robots.txt"
    assert not any(p.startswith("/en/internal/") for p in paths)


def test_our_user_agent_group_wins_over_star():
    # Our own group applies; the longest matching rule wins (see test_robots_matcher.py).
    robots = ("User-agent: *\nDisallow: /\n\n"
              "User-agent: translation-gap-checker\nDisallow: /en/private/\nAllow: /en/\n")
    crawler = make_crawler(MockSite({ROBOTS: (200, TEXT, robots)}), BASE + "/en/")
    assert crawler.load_robots() == "found"
    assert crawler.allowed(BASE + "/en/articles/x/")
    assert not crawler.allowed(BASE + "/en/private/x/")
    # The "*" group's "Disallow: /" does not apply: our own group is the one that counts.
    assert crawler.allowed(BASE + "/es/x/")


def test_star_group_applies_when_there_is_no_group_for_us():
    robots = "User-agent: otherbot\nAllow: /\n\nUser-agent: *\nDisallow: /es/\n"
    crawler = make_crawler(MockSite({ROBOTS: (200, TEXT, robots)}), BASE + "/en/")
    crawler.load_robots()
    assert crawler.allowed(BASE + "/en/x/")
    assert not crawler.allowed(BASE + "/es/x/")


def test_crawl_delay_3_means_3_seconds_between_requests():
    clock = FakeClock()
    index = html_page('<a href="/en/a/">a</a> <a href="/en/b/">b</a>')
    site = MockSite({ROBOTS: (200, TEXT, "User-agent: *\nCrawl-delay: 3\n"),
                     BASE + "/en/": (200, HTML, index)}, clock)
    crawler = make_crawler(site, BASE + "/en/", clock)
    crawler.load_robots()
    crawler.crawl()
    assert crawler.limiter.delay == 3
    times = [t for _, _, t in site.requests]
    assert len(times) == 4
    assert all(b - a >= 3 for a, b in zip(times, times[1:]))


def test_crawl_delay_below_one_second_does_not_lower_the_delay():
    site = MockSite({ROBOTS: (200, TEXT, "User-agent: *\nCrawl-delay: 0.2\n")})
    crawler = make_crawler(site, BASE + "/en/")
    crawler.load_robots()
    assert crawler.limiter.delay == 1.0


# -- robots.txt 404 / 410 ---------------------------------------------------

@pytest.mark.parametrize("code", [404, 410])
def test_missing_robots_allows_crawl_with_default_limits(code):
    site = MockSite({ROBOTS: (code, TEXT, "gone"), BASE + "/en/": (200, HTML, html_page("hi"))})
    crawler = make_crawler(site, BASE + "/en/")
    assert crawler.load_robots() == "not_found"
    crawler.crawl()
    assert site.urls() == [ROBOTS, BASE + "/en/"]


@pytest.mark.parametrize("lang, expected", [
    ("en", "No robots.txt found (404); crawling with default limits."),
    ("es", "No se encontró robots.txt (404); se rastrea con los límites predeterminados."),
])
def test_missing_robots_message_en_es(lang, expected, no_wait, tmp_path, capsys):
    server = DemoServer(robots_mode="404").start()
    try:
        code = check_gaps.run(["--url", server.url + "/en/", "--lang", lang, "--max-pages", "3",
                               "--out", str(tmp_path)], sleep=no_wait)
    finally:
        server.stop()
    assert code == 0
    assert expected in capsys.readouterr().out


# -- robots.txt 401 / 403: stop ---------------------------------------------

@pytest.mark.parametrize("code", [401, 403])
def test_forbidden_robots_stops_with_zero_page_requests(code, tmp_path, capsys):
    site = MockSite({ROBOTS: (code, TEXT, "no"), BASE + "/en/": (200, HTML, html_page("hi"))})
    assert run_cli(["--url", BASE + "/en/"], site, tmp_path) == 2
    assert site.urls() == [ROBOTS]
    assert f"robots.txt returned {code}" in capsys.readouterr().err


@pytest.mark.parametrize("lang, expected", [
    ("en", "If the site won't show its rules, this tool doesn't crawl it."),
    ("es", "Si el sitio no muestra sus reglas, esta herramienta no lo rastrea."),
])
def test_forbidden_robots_on_demo_server(lang, expected, no_wait, tmp_path, capsys):
    server = DemoServer(robots_mode="403").start()
    try:
        code = check_gaps.run(["--url", server.url + "/en/", "--lang", lang, "--out", str(tmp_path)],
                              sleep=no_wait)
    finally:
        server.stop()
    assert code == 2
    assert [e["path"] for e in server.log] == ["/robots.txt"]
    assert expected in capsys.readouterr().err


# -- robots.txt 5xx, timeout, connection error: stop with exit code 2 -------

@pytest.mark.parametrize("answer, message", [
    ((500, TEXT, "oops"), "server error (500)"),
    ((503, TEXT, "busy"), "server error (503)"),
    (httpx.ReadTimeout("slow"), "did not answer in time"),
    (httpx.ConnectError("refused"), "could not connect"),
])
def test_robots_errors_stop_before_any_page(answer, message, tmp_path, capsys):
    site = MockSite({ROBOTS: answer, BASE + "/en/": (200, HTML, html_page("hi"))})
    assert run_cli(["--url", BASE + "/en/"], site, tmp_path) == 2
    assert site.urls() == [ROBOTS]
    assert message in capsys.readouterr().err
    assert not (tmp_path / "translation_gaps.csv").exists()


def test_robots_500_on_demo_server(no_wait, tmp_path):
    server = DemoServer(robots_mode="500").start()
    try:
        code = check_gaps.run(["--url", server.url + "/en/", "--out", str(tmp_path)], sleep=no_wait)
    finally:
        server.stop()
    assert code == 2
    assert [e["path"] for e in server.log] == ["/robots.txt"]


# -- robots.txt redirects ---------------------------------------------------

def test_robots_same_site_redirect_is_followed():
    site = MockSite({ROBOTS: (301, {"location": "/rules/robots.txt"}, ""),
                     BASE + "/rules/robots.txt": (200, TEXT, "User-agent: *\nDisallow: /en/secret/\n")})
    crawler = make_crawler(site, BASE + "/en/")
    assert crawler.load_robots() == "found"
    assert not crawler.allowed(BASE + "/en/secret/a/")
    assert crawler.robots_requests == 2


def test_robots_cross_site_redirect_stops(tmp_path, capsys):
    site = MockSite({ROBOTS: (302, {"location": "https://example.com/robots.txt"}, "")})
    assert run_cli(["--url", BASE + "/en/"], site, tmp_path) == 2
    assert site.urls() == [ROBOTS]
    assert "redirects to another site" in capsys.readouterr().err


def test_robots_more_than_5_redirects_stops():
    routes = {f"{BASE}/r{i}.txt": (301, {"location": f"/r{i + 1}.txt"}, "") for i in range(10)}
    routes[ROBOTS] = (301, {"location": "/r0.txt"}, "")
    site = MockSite(routes)
    with pytest.raises(RobotsStop) as stop:
        make_crawler(site, BASE + "/en/").load_robots()
    assert stop.value.key == "robots_too_many_redirects"
    assert len(site.requests) == 6   # the first request + 5 hops
