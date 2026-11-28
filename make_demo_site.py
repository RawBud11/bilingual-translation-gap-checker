"""Build the demo help center in demo_site/ from the placeholder articles in kb/.

The demo company, Puentara, is fictional. The gaps are planted on purpose from
the fixed table below, with fixed dates, so the output is the same every time.
The generated HTML is committed; tests check that running this again gives
identical files.

Run: python make_demo_site.py
"""

import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KB_DIR = ROOT / "kb"
SITE_DIR = ROOT / "demo_site"

# One row per article pair: the planted gap and how the pages link to each other.
#   link: how EN points to ES ("hreflang" <link> in head, "switcher" <a hreflang>,
#         or "none" so the checker must guess the /es/ URL).
#   es_slug: URL slug of the Spanish page. None = no Spanish page is published.
#   date_tag: "meta" (article:modified_time) or "time" (<time itemprop=dateModified>).
#   es_date None = the Spanish page shows no date at all.
GAP_TABLE = [
    # num, en_slug, es_slug, link, en_date, es_date, date_tag, es_body_in_english, expected
    ("01", "lost-stolen-card", "tarjeta-perdida-robada", "hreflang", "2026-09-01", "2026-09-03", "meta", False, "ok"),
    ("02", "cant-log-in", "no-puedo-iniciar-sesion", "switcher", "2026-11-10", "2026-06-15", "meta", False, "es_outdated"),
    ("03", "identity-verification", "identity-verification", "none", "2026-08-20", "2026-08-20", "time", False, "ok"),
    ("04", "transfer-pending", "transferencia-pendiente", "hreflang", "2026-10-05", None, "meta", False, "missing_es"),
    ("05", "dispute-charge", None, "none", "2026-10-12", None, "meta", False, "missing_es"),
    ("06", "fees", "comisiones", "hreflang", "2026-07-01", "2026-07-02", "meta", True, "untranslated_es"),
    ("07", "tax-forms", "formularios-impuestos", "switcher", "2026-03-15", None, "time", False, "date_unknown"),
    ("08", "app-not-loading", "app-no-carga", "hreflang", "2026-09-25", "2026-09-26", "meta", False, "ok"),
]
# Spanish pages that the EN page links to but that are not published (they 404).
UNPUBLISHED_ES = {"04"}
HIGH = {"card_lost_stolen", "account_access", "identity_verification",
        "charge_dispute", "transfer_failed_pending"}

# Planted link problems. The 301 route itself lives in demo_server.py.
EXTRA_LINKS = {"08": [("/en/articles/old-fees/", "Old fees page"),
                      ("/en/articles/fees-2024/", "2024 fees")]}
EXPECTED_LINKS = [
    ("link", "/en/articles/old-fees/", "/en/articles/app-not-loading/", "redirect", ""),
    ("link", "/en/articles/fees-2024/", "/en/articles/app-not-loading/", "broken_link", ""),
    ("link", "/es/articles/transferencia-pendiente/", "/en/articles/transfer-pending/", "broken_hreflang", ""),
    ("link", "/en/internal/agent-notes/", "/en/", "robots_skipped", ""),
    ("link", "/en/internal/agent-notes/", "/es/", "robots_skipped", ""),
]

ROBOTS_TXT = "User-agent: *\nDisallow: /en/internal/\n"


def read_kb(path):
    """Return (front matter dict, markdown body). Skips the 'copied from' comment line."""
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^<!--.*?-->\s*", "", text, flags=re.S)
    _, front, body = text.split("---", 2)
    meta = dict(line.split(": ", 1) for line in front.strip().splitlines())
    return meta, body.strip()


def markdown_to_html(md):
    """Tiny converter for the kb files: ## headings, 1./- lists, > quotes, paragraphs."""
    out, list_tag = [], None
    for line in md.splitlines():
        line = line.strip()
        item = re.match(r"^(\d+\.|-)\s+(.*)", line)
        tag = ("ol" if item.group(1)[0].isdigit() else "ul") if item else None
        if list_tag and tag != list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None
        if not line:
            continue
        if item:
            if not list_tag:
                out.append(f"<{tag}>")
                list_tag = tag
            out.append(f"<li>{html.escape(item.group(2))}</li>")
        elif line.startswith("#"):
            level = min(len(line) - len(line.lstrip("#")), 6)
            out.append(f"<h{level}>{html.escape(line.lstrip('#').strip())}</h{level}>")
        elif line.startswith(">"):
            out.append(f"<blockquote>{html.escape(line[1:].strip())}</blockquote>")
        else:
            out.append(f"<p>{html.escape(line)}</p>")
    if list_tag:
        out.append(f"</{list_tag}>")
    return "\n".join(out)


def page(lang, title, body, head_extra="", switcher=""):
    home = "Puentara Help Center" if lang == "en" else "Centro de ayuda de Puentara"
    note = ("Fictional demo company. Placeholder content."
            if lang == "en" else "Empresa ficticia de demostración. Contenido de ejemplo.")
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<title>{html.escape(title)} | {home}</title>
{head_extra}</head>
<body>
<header><a href="/{lang}/">{home}</a> {switcher}</header>
<main>
{body}
</main>
<footer><p>{note}</p><p><a href="https://example.com/">example.com</a></p></footer>
</body>
</html>
"""


def date_markup(date, date_tag, lang):
    """Return (tag for <head>, tag for the article body) for one date."""
    if not date:
        return "", ""
    if date_tag == "meta":
        return f'<meta property="article:modified_time" content="{date}T09:00:00Z">\n', ""
    label = "Actualizado" if lang == "es" else "Updated"
    return "", f'<p>{label}: <time itemprop="dateModified" datetime="{date}">{date}</time></p>\n'


def article_page(lang, meta, body_md, date, date_tag, hreflang_pair, switch_to, extra_links):
    head, in_body = date_markup(date, date_tag, lang)
    head = f'<meta name="category" content="{meta["category"]}">\n' + head
    if hreflang_pair:  # both directions, as Google recommends
        for code, url in hreflang_pair:
            head += f'<link rel="alternate" hreflang="{code}" href="{url}">\n'
    switcher = ""
    if switch_to:
        code, url = switch_to
        label = "Español" if code == "es" else "English"
        switcher = f'<a hreflang="{code}" href="{url}">{label}</a>'
    links = "".join(f'<p><a href="{u}">{html.escape(t)}</a></p>\n' for u, t in extra_links)
    body = (f"<article>\n<h1>{html.escape(meta['title'])}</h1>\n{in_body}"
            f"{markdown_to_html(body_md)}\n{links}</article>")
    return page(lang, meta["title"], body, head, switcher)


def index_page(lang, entries):
    title = "Help articles" if lang == "en" else "Artículos de ayuda"
    items = "".join(f'<li><a href="{u}">{html.escape(t)}</a></li>\n' for u, t in entries)
    internal = ("Agent notes (internal)" if lang == "en" else "Notas para agentes (interno)")
    body = (f"<h1>{title}</h1>\n<ul>\n{items}</ul>\n"
            f'<p><a href="/en/internal/agent-notes/">{internal}</a></p>')
    other = "es" if lang == "en" else "en"
    switcher = f'<a hreflang="{other}" href="/{other}/">{"Español" if other == "es" else "English"}</a>'
    return page(lang, title, body, switcher=switcher)


def build_site():
    """Return {relative path: file text} for the whole demo site."""
    files = {"robots.txt": ROBOTS_TXT}
    en_index, es_index, expected = [], [], []
    for num, en_slug, es_slug, link, en_date, es_date, date_tag, es_in_en, status in GAP_TABLE:
        en_meta, en_md = read_kb(next(KB_DIR.glob(f"en/{num}-*.md")))
        es_meta, es_md = read_kb(next(KB_DIR.glob(f"es/{num}-*.md")))
        en_url = f"/en/articles/{en_slug}/"
        es_url = f"/es/articles/{es_slug}/" if es_slug else None
        pair = [("en", en_url), ("es", es_url)] if link == "hreflang" else None
        en_switch = ("es", es_url) if link == "switcher" else None
        files[f"en/articles/{en_slug}/index.html"] = article_page(
            "en", en_meta, en_md, en_date, date_tag, pair, en_switch, EXTRA_LINKS.get(num, []))
        en_index.append((en_url, en_meta["title"]))
        if es_slug and num not in UNPUBLISHED_ES:
            es_switch = ("en", en_url) if link == "switcher" else None
            files[f"es/articles/{es_slug}/index.html"] = article_page(
                "es", es_meta, en_md if es_in_en else es_md, es_date, date_tag, pair, es_switch, [])
            es_index.append((es_url, es_meta["title"]))
        priority = "high" if en_meta["category"] in HIGH else "normal"
        expected.append(("article", en_url, "", status, priority))
    files["en/index.html"] = index_page("en", en_index)
    files["es/index.html"] = index_page("es", es_index)
    files["en/internal/agent-notes/index.html"] = page(
        "en", "Agent notes (internal)",
        "<h1>Agent notes (internal)</h1>\n<p>robots.txt asks crawlers not to visit this page, "
        "so the checker lists the link and never requests it.</p>")
    rows = [("kind", "url", "source", "status", "priority")] + expected + EXPECTED_LINKS
    files["expected.csv"] = "".join(",".join(r) + "\n" for r in rows)
    return files


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    files = build_site()
    for rel, text in files.items():
        path = SITE_DIR / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        # newline="\n" keeps the files byte-identical on Windows and Linux.
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {len(files)} files to {SITE_DIR}")


if __name__ == "__main__":
    main()
