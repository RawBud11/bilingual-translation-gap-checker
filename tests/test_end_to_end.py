"""End to end: crawl the demo site and compare with demo_site/expected.csv.

The waits are skipped with a no-op sleep so this runs in about a second; the
rate limit itself is proven in test_crawler_rules.py. Sample data only.
"""

import csv
from pathlib import Path
from urllib.parse import urlsplit

import pytest

import check_gaps
import make_demo_site
from gapcheck.report import STRINGS

ROOT = Path(__file__).resolve().parent.parent


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def path_of(url):
    return urlsplit(url).path if url else ""


def expected():
    rows = read_csv(ROOT / "demo_site" / "expected.csv")[1:]
    articles = {url: (status, prio) for kind, url, _, status, prio in rows if kind == "article"}
    links = sorted((status, url, src) for kind, url, src, status, _ in rows if kind == "link")
    return articles, links


@pytest.fixture
def demo_run(tmp_path, no_wait, capsys):
    def go(lang):
        out = tmp_path / lang
        assert check_gaps.run(["--demo", "--lang", lang, "--out", str(out)], sleep=no_wait) == 0
        return out, capsys.readouterr().out
    return go


def test_demo_finds_exactly_the_planted_gaps(demo_run):
    out, _ = demo_run("en")
    gaps = read_csv(out / "translation_gaps.csv")
    assert gaps[0] == STRINGS["en"]["csv_gaps"]
    found = {path_of(r[0]): (r[4], r[3]) for r in gaps[1:]}
    want_articles, want_links = expected()
    assert found == want_articles
    links = sorted((r[0], path_of(r[2]), path_of(r[1])) for r in read_csv(out / "link_issues.csv")[1:])
    assert links == want_links


def test_demo_details_for_planted_gaps(demo_run):
    out, text = demo_run("en")
    rows = {path_of(r[0]): r for r in read_csv(out / "translation_gaps.csv")[1:]}
    assert rows["/en/articles/cant-log-in/"][10] == "148"
    assert rows["/en/articles/identity-verification/"][6] == "url_pattern"
    assert rows["/en/articles/lost-stolen-card/"][6] == "hreflang"
    assert rows["/en/articles/transfer-pending/"][11] == "Linked Spanish page returns 404"
    redirect = [r for r in read_csv(out / "link_issues.csv") if r[0] == "redirect"][0]
    assert (redirect[3], path_of(redirect[4])) == ("301", "/en/articles/fees/")
    assert "External links found: 1 (counted, never requested)." in text
    assert "High priority (urgent topics):" in text


def test_demo_in_spanish_has_spanish_headers_notes_and_summary(demo_run):
    out, text = demo_run("es")
    gaps = read_csv(out / "translation_gaps.csv")
    assert gaps[0] == STRINGS["es"]["csv_gaps"]
    assert "Categoría" in gaps[0] and "URL en español" in gaps[0]
    notes = {path_of(r[0]): r[11] for r in gaps[1:]}
    assert notes["/en/articles/cant-log-in/"] == \
        "La versión en español está 148 días atrasada respecto a la versión en inglés"
    # Status codes stay in English on purpose.
    assert {r[4] for r in gaps[1:]} == {"ok", "missing_es", "es_outdated", "untranslated_es", "date_unknown"}
    assert read_csv(out / "link_issues.csv")[0] == STRINGS["es"]["csv_links"]
    assert "Modo demo:" in text
    assert "Revisa " in text and "en Excel o impórtalo en Google Sheets." in text


def test_csv_files_start_with_a_bom_for_excel(demo_run):
    out, _ = demo_run("es")
    for name in ("translation_gaps.csv", "link_issues.csv"):
        raw = (out / name).read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf")
        assert "Página".encode("utf-8") in raw or "Título".encode("utf-8") in raw


def test_demo_site_regenerates_identically():
    for rel, text in make_demo_site.build_site().items():
        on_disk = (ROOT / "demo_site" / rel).read_bytes()
        assert on_disk == text.encode("utf-8"), f"{rel} is out of date: run python make_demo_site.py"


def test_demo_site_spanish_pages_keep_accents():
    html = (ROOT / "demo_site" / "es" / "articles" / "tarjeta-perdida-robada" / "index.html").read_text(encoding="utf-8")
    assert "Perdí mi tarjeta" in html and "Español" not in html  # hreflang page, no switcher
    assert "Centro de ayuda de Puentara" in html


def test_demo_server_routes(demo_server):
    import httpx
    with httpx.Client(base_url=demo_server.url, follow_redirects=False) as client:
        assert client.get("/robots.txt").text.startswith("User-agent: *")
        moved = client.get("/en/articles/old-fees/")
        assert (moved.status_code, moved.headers["location"]) == (301, "/en/articles/fees/")
        assert client.get("/en/articles/fees-2024/").status_code == 404
        assert client.get("/es/articles/transferencia-pendiente/").status_code == 404
        assert client.get("/es/").status_code == 200
