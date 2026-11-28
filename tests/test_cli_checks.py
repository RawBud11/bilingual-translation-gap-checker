"""Option checks and "nothing was checked" cases. Network: httpx.MockTransport only."""

from datetime import date

import pytest

import check_gaps
from conftest import BASE, HTML, ROBOTS, TEXT, MockSite, html_page, make_crawler, run_cli
from gapcheck.compare import compare_article
from gapcheck.crawler import Fetch
from gapcheck.pages import parse_page


@pytest.fixture
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network or demo server used before the option check")
    monkeypatch.setattr(check_gaps.httpx, "Client", fail)
    monkeypatch.setattr(check_gaps, "DemoServer", fail)


# -- --delay ----------------------------------------------------------------

@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "61"])
@pytest.mark.parametrize("lang, expected", [
    ("en", "--delay must be a number of seconds from 1 to 60"),
    ("es", "--delay debe ser un número de segundos entre 1 y 60"),
])
def test_delay_must_be_finite_and_at_most_60(value, lang, expected, no_network, capsys):
    assert check_gaps.run(["--demo", f"--delay={value}", "--lang", lang]) == 2
    assert expected in capsys.readouterr().err


def test_nan_delay_falls_back_to_one_second_in_the_limiter():
    from gapcheck.crawler import RateLimiter
    assert RateLimiter(float("nan")).delay == 1.0


# -- --contact --------------------------------------------------------------

@pytest.mark.parametrize("contact", ["José@example.com", "a@example.com\r\nX-Evil: 1",
                                     "tab\there", "x" * 101, "me (ops)", " padded", ""])
@pytest.mark.parametrize("lang, expected", [
    ("en", "--contact must be plain text without accents, line breaks or parentheses"),
    ("es", "--contact debe ser texto simple, sin tildes, saltos de línea ni paréntesis"),
])
def test_bad_contact_gives_a_clean_error(contact, lang, expected, no_network, capsys):
    assert check_gaps.run(["--demo", "--contact", contact, "--lang", lang]) == 2
    assert expected in capsys.readouterr().err


def test_good_contact_is_accepted(tmp_path):
    site = MockSite({ROBOTS: (404, TEXT, ""), BASE + "/en/": (200, HTML, html_page("hi"))})
    contact = "web-team@example.com, https://example.com/contact"
    assert run_cli(["--url", BASE + "/en/", "--contact", contact], site, tmp_path) == 0


# -- nothing was checked ----------------------------------------------------

@pytest.mark.parametrize("lang, expected", [
    ("en", "Nothing was checked: robots.txt blocks the start URL"),
    ("es", "No se revisó nada: robots.txt bloquea la URL de inicio"),
])
def test_start_url_blocked_by_robots(lang, expected, tmp_path, capsys):
    site = MockSite({ROBOTS: (200, TEXT, "User-agent: *\nDisallow: /\n")})
    assert run_cli(["--url", BASE + "/en/", "--lang", lang], site, tmp_path) == 2
    assert site.urls() == [ROBOTS]
    out = capsys.readouterr()
    assert expected in out.err
    assert "No translation gaps found" not in out.out
    assert "No se encontraron brechas" not in out.out


@pytest.mark.parametrize("answer, expected", [
    ((500, HTML, "boom"), "returned 500"),
    ((200, {"content-type": "application/pdf"}, "%PDF"), "is not an HTML page"),
    ((301, {"location": "https://example.com/"}, ""), "could not be fetched (redirects to another site)"),
])
def test_start_url_that_fails(answer, expected, tmp_path, capsys):
    site = MockSite({ROBOTS: (404, TEXT, ""), BASE + "/en/": answer})
    assert run_cli(["--url", BASE + "/en/"], site, tmp_path) == 2
    assert expected in capsys.readouterr().err


@pytest.mark.parametrize("lang, expected", [
    ("en", "Nothing was checked: no English articles were found."),
    ("es", "No se revisó nada: no se encontraron artículos en inglés."),
])
def test_zero_articles_says_so(lang, expected, tmp_path, capsys):
    site = MockSite({ROBOTS: (404, TEXT, ""), BASE + "/en/": (200, HTML, html_page("<p>Just a menu</p>"))})
    assert run_cli(["--url", BASE + "/en/", "--lang", lang], site, tmp_path) == 0
    out = capsys.readouterr().out
    assert expected in out
    assert "No translation gaps found" not in out and "No se encontraron brechas" not in out
    # "Nothing was checked" is the last line, and no empty CSVs are written.
    assert out.strip().splitlines()[-1].startswith(expected)
    assert "Wrote" not in out and "Se guardaron" not in out
    assert list(tmp_path.glob("*.csv")) == []


@pytest.mark.parametrize("lang, note", [
    ("en", 'Linked Spanish page is marked lang="en"'),
    ("es", 'La página en español enlazada está marcada lang="en"'),
])
def test_spanish_link_to_an_english_page_writes_both_csvs(lang, note, tmp_path):
    import csv
    article = '<article><h1>Help</h1><p>Reset your password in the app.</p></article>'
    head_en = '<link rel="alternate" hreflang="es" href="/es/a/">'
    site = MockSite({ROBOTS: (404, TEXT, ""),
                     BASE + "/en/": (200, HTML, html_page('<a href="/en/a/">a</a>')),
                     BASE + "/en/a/": (200, HTML, html_page(article, head=head_en)),
                     BASE + "/es/a/": (200, HTML, html_page(article, lang="en-US"))})
    assert run_cli(["--url", BASE + "/en/", "--lang", lang], site, tmp_path) == 0
    with open(tmp_path / "translation_gaps.csv", encoding="utf-8-sig", newline="") as f:
        gaps = list(csv.reader(f))
    with open(tmp_path / "link_issues.csv", encoding="utf-8-sig", newline="") as f:
        links = list(csv.reader(f))
    assert len(gaps) == 2 and gaps[1][4] == "untranslated_es" and gaps[1][11] == note
    assert len(links) == 1   # header only: no link problems on this site


# -- malformed links --------------------------------------------------------

def test_malformed_href_is_skipped_and_counted(tmp_path, capsys):
    body = '<a href="http://[bad/">bad</a> <a href="/en/ok/">ok</a>'
    head = '<link rel="alternate" hreflang="es" href="http://[bad/es/">'
    site = MockSite({ROBOTS: (404, TEXT, ""),
                     BASE + "/en/": (200, HTML, html_page(body, head=head)),
                     BASE + "/en/ok/": (200, HTML, html_page("ok"))})
    crawler = make_crawler(site, BASE + "/en/")
    crawler.load_robots()
    crawler.crawl()
    assert crawler.bad_links == 1
    assert site.urls() == [ROBOTS, BASE + "/en/", BASE + "/en/ok/"]
    assert run_cli(["--url", BASE + "/en/"], MockSite(site.routes), tmp_path) == 0
    assert "Malformed links skipped: 1" in capsys.readouterr().out


def test_malformed_redirect_location_does_not_crash():
    site = MockSite({ROBOTS: (404, TEXT, ""), BASE + "/en/": (301, {"location": "http://[bad/"}, "")})
    crawler = make_crawler(site, BASE + "/en/")
    crawler.load_robots()
    crawler.crawl()
    assert crawler.fetched[BASE + "/en/"].skipped in ("error", "redirect_offsite")


# -- dates in UTC -----------------------------------------------------------

def test_timezone_aware_dates_are_compared_in_utc():
    def page(url, lang, stamp, body):
        head = f'<meta property="article:modified_time" content="{stamp}">'
        return parse_page(url, html_page(f"<article>{body}</article>", lang=lang, head=head))
    en = page(BASE + "/en/a/", "en", "2026-11-11T01:00+00:00", "<p>Reset your password in the app.</p>")
    es = page(BASE + "/es/a/", "es", "2026-11-10T20:00-05:00",
              "<p>Restablece tu contraseña desde la app de tu cuenta.</p>")
    assert en.modified == es.modified == date(2026, 11, 11)
    row, _ = compare_article(en, lambda url: Fetch(url, 200, url, page=es))
    assert row["status"] == "ok"
