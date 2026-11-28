"""Strings and CSV exports: both languages complete, Spanish keeps accents, Excel-safe files."""

import re
import string

from gapcheck.report import STRINGS, note_text, t, write_gaps_csv, write_links_csv


def placeholders(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_every_key_exists_in_both_languages():
    assert set(STRINGS["en"]) == set(STRINGS["es"])


def test_both_languages_use_the_same_placeholders():
    for key, en in STRINGS["en"].items():
        es = STRINGS["es"][key]
        if isinstance(en, list):
            assert len(en) == len(es), key
        else:
            assert placeholders(en) == placeholders(es), key


def test_spanish_keeps_accents_and_enye():
    spanish = " ".join(v if isinstance(v, str) else " ".join(v) for v in STRINGS["es"].values())
    for word in ["solicitud", "Categoría", "Título", "español", "días", "Revisa", "impórtalo",
                 "se detuvo".capitalize(), "página"]:
        assert word in spanish, word
    assert "ñ" in spanish and "í" in spanish and "ó" in spanish
    # No accidental mojibake such as "Ã±" from a wrong encoding.
    assert not re.search("Ã|Â", spanish)


def test_spanish_uses_tu_not_usted():
    spanish = " ".join(v for v in STRINGS["es"].values() if isinstance(v, str)).lower()
    assert "usted" not in spanish
    assert "revisa" in spanish and "inténtalo" in spanish


def test_skip_reasons_are_translated():
    assert t("es", "note_es_not_checked", reason="robots") == \
        "No se revisó la página en español (bloqueada por robots.txt)"
    assert note_text("en", ("note_es_behind", {"days": 3})) == \
        "Spanish version is 3 days older than the English one"
    assert note_text("en", ("", {})) == ""


def sample_row():
    return {"en_url": "http://127.0.0.1/en/a/", "en_title": "A", "category": "fees",
            "priority": "normal", "status": "es_outdated", "es_url": "http://127.0.0.1/es/a/",
            "paired_by": "hreflang", "en_date": "2026-11-10", "es_date": "2026-11-01",
            "date_source": "en=meta; es=meta", "days_behind": 9,
            "note": ("note_es_behind", {"days": 9})}


def test_csv_is_utf8_with_bom_and_spanish_headers(tmp_path):
    path = tmp_path / "gaps.csv"
    write_gaps_csv(path, [sample_row()], "es")
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    assert text.splitlines()[0].startswith("URL en inglés,Título en inglés,Categoría")
    assert "está 9 días atrasada" in text


def test_links_csv_in_english(tmp_path):
    path = tmp_path / "links.csv"
    write_links_csv(path, [{"issue": "broken_link", "source": "s", "link": "l", "code": 404,
                            "redirect_to": "", "note": ("note_broken", {})}], "en")
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0] == "Issue,Found on page,Link,HTTP status,Redirects to,Note"
    assert lines[1] == "broken_link,s,l,404,,Broken link; fix or remove it"


def test_every_note_formats_with_the_params_the_code_passes():
    """Find every ("note_...", {...}) in the code and format it in both languages.

    Catches a placeholder name clash (like "lang", which t() already uses) before a
    real crawl hits it.
    """
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "gapcheck"
    source = "".join((root / name).read_text(encoding="utf-8") for name in ("compare.py", "crawler.py"))
    used = {}
    for key, params in re.findall(r'\("(note_\w+)", \{([^}]*)\}\)', source):
        used[key] = {name: "x" for name in re.findall(r'"(\w+)":', params)}
    for key in re.findall(r'"(note_\w+)"', source):   # passed as (which, {}) in compare.py
        used.setdefault(key, {})
    note_keys = {k for k in STRINGS["en"] if k.startswith("note_")}
    assert set(used) == note_keys
    for lang in ("en", "es"):
        for key, params in used.items():
            assert note_text(lang, (key, dict(params)))
