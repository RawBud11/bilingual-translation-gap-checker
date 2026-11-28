"""RFC 9309 matching in gapcheck/robots.py.

These tests never call urllib.robotparser, so they give the same result on
every Python version. Network: httpx.MockTransport only.
"""

import pytest

from conftest import BASE, HTML, ROBOTS, TEXT, FakeClock, MockSite, html_page, make_crawler, run_cli
from gapcheck.crawler import UA_TOKEN
from gapcheck.robots import parse_robots


def allowed(robots, path):
    return parse_robots(robots, UA_TOKEN).allowed(BASE + path)


# The four cases the reviewer saw Python 3.13's robotparser get wrong.
REVIEW_CASES = [
    ("User-agent: *\nAllow: /en/\nDisallow: /en/internal/\n", "/en/internal/secret/"),
    ("User-agent: translation-gap-checker\nAllow: /\nDisallow: /en/private/\n", "/en/private/x/"),
    ("User-agent: *\nDisallow: /*/internal/\n", "/en/internal/secret/"),
    ("User-agent: *\nDisallow: /*?\n", "/en/a/?q=1"),
]


@pytest.mark.parametrize("robots, path", REVIEW_CASES)
def test_review_cases_are_disallowed(robots, path):
    assert not allowed(robots, path)


@pytest.mark.parametrize("robots, path", REVIEW_CASES)
def test_review_cases_are_never_requested_in_a_crawl(robots, path):
    site = MockSite({ROBOTS: (200, TEXT, robots),
                     BASE + "/en/": (200, HTML, html_page(f'<a href="{path}">x</a>'))})
    crawler = make_crawler(site, BASE + "/en/")
    crawler.load_robots()
    crawler.crawl()
    assert BASE + path not in site.urls()
    assert crawler.robots_skipped == [(BASE + "/en/", BASE + path)]


def test_longest_match_wins_whatever_the_order():
    robots = "User-agent: *\nDisallow: /en/\nAllow: /en/articles/\n"
    assert allowed(robots, "/en/articles/fees/")
    assert not allowed(robots, "/en/other/")


def test_allow_wins_a_tie():
    robots = "User-agent: *\nDisallow: /en/page\nAllow: /en/page\n"
    assert allowed(robots, "/en/page")


def test_dollar_anchors_the_end():
    robots = "User-agent: *\nDisallow: /*.pdf$\n"
    assert not allowed(robots, "/docs/form.pdf")
    assert allowed(robots, "/docs/form.pdf?download=1")
    assert allowed(robots, "/docs/form.pdfx")


def test_empty_disallow_allows_everything():
    assert allowed("User-agent: *\nDisallow:\n", "/en/anything/")


def test_no_matching_rule_and_robots_txt_itself_are_allowed():
    robots = "User-agent: *\nDisallow: /\n"
    assert not allowed(robots, "/en/")
    assert allowed(robots, "/robots.txt")
    assert allowed("User-agent: *\nDisallow: /es/\n", "/en/")


def test_our_group_is_chosen_over_star_and_other_bots():
    robots = ("User-agent: otherbot\nDisallow: /en/\n\n"
              "User-agent: *\nDisallow: /\n\n"
              "User-Agent: Translation-Gap-Checker\nDisallow: /es/\n")
    assert allowed(robots, "/en/x/")          # "*" and otherbot rules do not apply to us
    assert not allowed(robots, "/es/x/")


def test_star_group_when_no_group_names_us_and_groups_merge():
    robots = ("User-agent: otherbot\nUser-agent: *\nDisallow: /a/\n\n"
              "User-agent: *\nDisallow: /b/\n")
    assert not allowed(robots, "/a/x")
    assert not allowed(robots, "/b/x")
    assert allowed(robots, "/c/x")


def test_paths_are_case_sensitive_and_percent_normalised():
    robots = "User-agent: *\nDisallow: /En/\nDisallow: /caf%C3%A9/\nDisallow: /a%2db/\n"
    assert allowed(robots, "/en/x/")
    assert not allowed(robots, "/En/x/")
    assert not allowed(robots, "/café/menu")
    assert not allowed(robots, "/a-b/")


def test_comments_and_unknown_lines_are_ignored():
    robots = "# hello\nUser-agent: * # everyone\nSitemap: /sitemap.xml\nDisallow: /x/ # private\n"
    assert not allowed(robots, "/x/1")
    assert allowed(robots, "/y/1")


@pytest.mark.parametrize("value, expected", [
    ("1.5", 1.5), ("3", 3.0), ("0", 0.0), ("-2", None), ("nan", None), ("inf", None), ("soon", None),
])
def test_crawl_delay_is_parsed_as_a_finite_number(value, expected):
    assert parse_robots(f"User-agent: *\nCrawl-delay: {value}\n", UA_TOKEN).crawl_delay == expected


def test_fractional_crawl_delay_1_5_is_used():
    clock = FakeClock()
    site = MockSite({ROBOTS: (200, TEXT, "User-agent: *\nCrawl-delay: 1.5\n"),
                     BASE + "/en/": (200, HTML, html_page('<a href="/en/a/">a</a>'))}, clock)
    crawler = make_crawler(site, BASE + "/en/", clock)
    crawler.load_robots()
    crawler.crawl()
    assert crawler.limiter.delay == 1.5
    times = [t for _, _, t in site.requests]
    assert len(times) == 3 and all(b - a >= 1.5 for a, b in zip(times, times[1:]))


@pytest.mark.parametrize("lang, expected", [
    ("en", "robots.txt returned 429 (too many requests)"),
    ("es", "robots.txt respondió 429 (demasiadas solicitudes)"),
])
def test_robots_429_stops_like_a_server_error(lang, expected, tmp_path, capsys):
    site = MockSite({ROBOTS: (429, TEXT, "slow down"), BASE + "/en/": (200, HTML, html_page("hi"))})
    assert run_cli(["--url", BASE + "/en/", "--lang", lang], site, tmp_path) == 2
    assert site.urls() == [ROBOTS]
    assert expected in capsys.readouterr().err


# -- round 2: BOM, encoded reserved characters, group splitting, speed -------

BOM_ROBOTS = "﻿User-agent: *\nDisallow: /en/internal/\n"


def test_utf8_bom_does_not_hide_the_rules():
    assert not allowed(BOM_ROBOTS, "/en/internal/secret/")


def test_utf8_bom_robots_in_a_crawl():
    body = '<a href="/en/internal/secret/">a</a> <a href="/es/internal/secret/">b</a>'
    site = MockSite({ROBOTS: (200, TEXT, BOM_ROBOTS + "Disallow: /es/internal/\n"),
                     BASE + "/en/": (200, HTML, html_page(body))})
    crawler = make_crawler(site, BASE + "/en/")
    crawler.load_robots()
    crawler.crawl()
    assert site.urls() == [ROBOTS, BASE + "/en/"]
    assert len(crawler.robots_skipped) == 2


def test_encoded_slash_is_not_a_real_slash():
    robots = "User-agent: *\nDisallow: /en/a/\nAllow: /en/a%2Fx\n"
    assert not allowed(robots, "/en/a/x")
    assert allowed(robots, "/en/a%2fx")   # hex case does not matter


def test_encoded_star_is_not_a_wildcard():
    robots = "User-agent: *\nDisallow: /x/\nAllow: /x/%2A\n"
    assert not allowed(robots, "/x/anything")
    assert allowed(robots, "/x/%2a")


@pytest.mark.parametrize("between", ["Crawl-delay: 1", "Sitemap: http://127.0.0.1:8000/sitemap.xml"])
def test_lines_between_user_agents_do_not_split_the_group(between):
    robots = f"User-agent: translation-gap-checker\n{between}\nUser-agent: *\nDisallow: /en/internal/\n"
    assert not allowed(robots, "/en/internal/secret/")


def test_crawl_delay_stays_with_its_group():
    robots = "User-agent: translation-gap-checker\nCrawl-delay: 2\nUser-agent: *\nDisallow: /x/\n"
    assert parse_robots(robots, UA_TOKEN).crawl_delay == 2.0


@pytest.mark.parametrize("pattern, path, expected", [
    ("/a*b*c", "/a-b-c-d", True), ("/a*b*c$", "/a-b-c-d", False), ("/a*b*c$", "/abxbc", True),
    ("/a*$", "/a/anything", True), ("/*.pdf$", "/x.pdf.pdf", True), ("/a*bb$", "/ab", False),
])
def test_wildcard_matcher(pattern, path, expected):
    from gapcheck.robots import wildcard_match
    assert wildcard_match(pattern, path) is expected


@pytest.mark.parametrize("stars", [10, 25, 30])
def test_many_wildcards_are_fast(stars):
    import time
    robots = "User-agent: *\nDisallow: /" + "*a" * stars + "b\n"
    rules = parse_robots(robots, UA_TOKEN)
    started = time.perf_counter()
    result = rules.allowed(BASE + "/" + "a" * 200)
    assert time.perf_counter() - started < 0.1
    assert result is True   # no "b" in the URL, so the rule does not match
