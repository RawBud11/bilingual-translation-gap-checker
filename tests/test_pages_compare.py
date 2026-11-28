"""Unit tests on small HTML strings: page facts, pairing order, statuses, priority."""

from datetime import date

import pytest

from conftest import html_page
from gapcheck.compare import compare_article, priority, spanish_candidate, swap_en_es
from gapcheck.crawler import Fetch
from gapcheck.language import detect_language
from gapcheck.pages import parse_page

EN_URL = "http://127.0.0.1:8000/en/articles/x/"
ES_URL = "http://127.0.0.1:8000/es/articles/x/"
EN_TEXT = "<article><h1>Help</h1><p>If you can't log in to your account, reset your password.</p></article>"
ES_TEXT = ("<article><h1>Ayuda</h1><p>Si no puedes iniciar sesión en tu cuenta, "
           "restablece tu contraseña desde la app.</p></article>")


def meta_date(value):
    return f'<meta property="article:modified_time" content="{value}">'


# -- pages.py ---------------------------------------------------------------

@pytest.mark.parametrize("html_lang, url, expected", [
    ("es-419", EN_URL, "es"), ("EN-us", ES_URL, "en"), ("", ES_URL, "es"), ("", "http://h/x/", ""),
])
def test_page_language_from_html_lang_then_url(html_lang, url, expected):
    html = f'<html lang="{html_lang}"><body><p>x</p></body></html>' if html_lang else "<p>x</p>"
    assert parse_page(url, html).lang == expected


def test_title_category_and_article_flag():
    page = parse_page(EN_URL, html_page(EN_TEXT, head='<meta name="category" content="fees">'))
    assert (page.title, page.category, page.is_article) == ("Help", "fees", True)
    assert parse_page(EN_URL, html_page("<p>no article</p>")).category == "unknown"
    assert parse_page(EN_URL, html_page("<p>index</p>")).is_article is False


def test_hreflang_and_switcher_are_absolute_and_es_variants_count():
    head = '<link rel="alternate" hreflang="es-419" href="/es/articles/x/#top">'
    body = '<a hreflang="es-MX" href="../../../es/otro/">Español</a>'
    page = parse_page(EN_URL, html_page(body, head=head))
    assert page.hreflang == {"es": ES_URL}
    assert page.switcher == {"es": "http://127.0.0.1:8000/es/otro/"}


@pytest.mark.parametrize("head, body, headers, expected", [
    (meta_date("2026-11-10T09:00:00Z"), '<time itemprop="dateModified" datetime="2020-01-01">',
     {}, (date(2026, 11, 10), "meta")),
    ("", '<time itemprop="dateModified" datetime="2026-08-20">Aug 20</time>',
     {"last-modified": "Mon, 05 Jan 2026 10:00:00 GMT"}, (date(2026, 8, 20), "time")),
    ("", "<p>no date</p>", {"last-modified": "Mon, 05 Jan 2026 10:00:00 GMT"}, (date(2026, 1, 5), "http")),
    ("", '<time datetime="2026-08-20">published, not modified</time>', {}, (None, "")),
    (meta_date("not a date"), "", {}, (None, "")),
])
def test_date_first_match_wins_and_never_guesses(head, body, headers, expected):
    page = parse_page(EN_URL, html_page(body, head=head), headers)
    assert (page.modified, page.date_source) == expected


def test_links_are_absolute_without_fragments_and_only_http():
    body = ('<a href="/en/a/#step-2">a</a> <a href="b/">b</a> <a href="mailto:x@example.com">m</a>'
            '<a href="javascript:void(0)">j</a> <a href="https://example.com/">e</a>')
    assert parse_page(EN_URL, html_page(body)).links == [
        "http://127.0.0.1:8000/en/a/", EN_URL + "b/", "https://example.com/"]


# -- compare.py: pairing order ----------------------------------------------

def en_page(head="", body=EN_TEXT, category="fees", day="2026-11-10"):
    head = f'<meta name="category" content="{category}">' + (meta_date(day) if day else "") + head
    return parse_page(EN_URL, html_page(body, head=head))


def es_fetch(url=ES_URL, body=ES_TEXT, day="2026-11-10", lang="es", status=200):
    page = parse_page(url, html_page(body, lang=lang, head=meta_date(day) if day else ""))
    return Fetch(url, status=status, final_url=url, page=page if status == 200 else None)


def test_pairing_order_hreflang_then_switcher_then_url_pattern():
    both = en_page(head='<link rel="alternate" hreflang="es" href="/es/a/">',
                   body=EN_TEXT + '<a hreflang="es" href="/es/b/">ES</a>')
    assert spanish_candidate(both) == ("http://127.0.0.1:8000/es/a/", "hreflang")
    switcher = en_page(body=EN_TEXT + '<a hreflang="es" href="/es/b/">ES</a>')
    assert spanish_candidate(switcher) == ("http://127.0.0.1:8000/es/b/", "switcher")
    assert spanish_candidate(en_page()) == (ES_URL, "url_pattern")


def test_swap_only_touches_a_whole_en_segment():
    assert swap_en_es("http://h/en/articles/en-route/") == "http://h/es/articles/en-route/"
    assert swap_en_es("http://h/help/en") == "http://h/help/es"
    assert swap_en_es("http://h/english/x/") is None


# -- compare.py: statuses ---------------------------------------------------

def check(en, fetches, grace=0):
    return compare_article(en, lambda url: fetches.get(url, Fetch(url, status=404, final_url=url)), grace)


def test_ok_when_dates_match():
    row, issues = check(en_page(), {ES_URL: es_fetch()})
    assert (row["status"], row["paired_by"], row["date_source"]) == ("ok", "url_pattern", "en=meta; es=meta")
    assert issues == []


def test_missing_when_probe_404():
    row, _ = check(en_page(), {})
    assert (row["status"], row["es_url"], row["note"][0]) == ("missing_es", "", "note_no_es_found")


def test_missing_with_broken_hreflang_issue():
    en = en_page(head='<link rel="alternate" hreflang="es" href="/es/articles/x/">')
    row, issues = check(en, {})
    assert row["status"] == "missing_es"
    assert row["note"] == ("note_linked_es_error", {"code": 404})
    assert [(i["issue"], i["code"]) for i in issues] == [("broken_hreflang", 404)]


def test_redirected_hreflang_is_flagged_but_still_compared():
    en = en_page(head='<link rel="alternate" hreflang="es" href="/es/old/">')
    moved = es_fetch()
    moved.hops = [("http://127.0.0.1:8000/es/old/", 301, ES_URL)]
    row, issues = check(en, {"http://127.0.0.1:8000/es/old/": moved})
    assert row["status"] == "ok"
    assert issues[0]["issue"] == "hreflang_redirect"


def test_outdated_with_days_behind_and_grace_days():
    row, _ = check(en_page(day="2026-11-10"), {ES_URL: es_fetch(day="2026-06-15")})
    assert (row["status"], row["days_behind"]) == ("es_outdated", 148)
    row, _ = check(en_page(day="2026-11-10"), {ES_URL: es_fetch(day="2026-11-05")}, grace=5)
    assert row["status"] == "ok"
    row, _ = check(en_page(day="2026-11-10"), {ES_URL: es_fetch(day="2026-11-04")}, grace=5)
    assert row["status"] == "es_outdated"


def test_spanish_page_newer_than_english_is_ok():
    row, _ = check(en_page(day="2026-01-01"), {ES_URL: es_fetch(day="2026-02-01")})
    assert row["status"] == "ok"


def test_untranslated_when_es_page_text_is_english():
    row, _ = check(en_page(), {ES_URL: es_fetch(body=EN_TEXT)})
    assert row["status"] == "untranslated_es"
    assert row["note"][0] == "note_es_in_english"


def test_untranslated_when_linked_page_is_marked_english():
    row, _ = check(en_page(), {ES_URL: es_fetch(lang="en")})
    assert (row["status"], row["note"]) == ("untranslated_es", ("note_es_not_marked", {"page_lang": "en"}))


@pytest.mark.parametrize("en_day, es_day, note", [
    ("2026-11-10", None, "note_no_date_es"), (None, "2026-11-10", "note_no_date_en"),
    (None, None, "note_no_date_both"),
])
def test_date_unknown_never_guesses(en_day, es_day, note):
    row, _ = check(en_page(day=en_day), {ES_URL: es_fetch(day=es_day)})
    assert (row["status"], row["note"][0], row["days_behind"]) == ("date_unknown", note, "")


def test_spanish_page_not_checked_is_date_unknown_not_missing():
    row, _ = check(en_page(), {ES_URL: Fetch(ES_URL, skipped="robots")})
    assert row["status"] == "date_unknown"
    assert row["note"] == ("note_es_not_checked", {"reason": "robots"})


@pytest.mark.parametrize("category, expected", [
    ("card_lost_stolen", "high"), ("account_access", "high"), ("identity_verification", "high"),
    ("charge_dispute", "high"), ("transfer_failed_pending", "high"), ("fees", "normal"),
    ("tax_forms", "normal"), ("app_bug", "normal"), ("general_question", "normal"),
    ("unknown", "normal"),
])
def test_priority(category, expected):
    assert priority(category) == expected
    row, _ = check(en_page(category=category), {})
    assert row["priority"] == expected


# -- copied language detector: Spanish in, Spanish out ----------------------

def test_language_detector_on_both_languages():
    assert detect_language("Congela tu tarjeta de inmediato en la app y luego repórtala.") == "es"
    assert detect_language("Freeze your card right away in the app, then report it.") == "en"
