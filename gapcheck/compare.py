"""Pair each English article with its Spanish version and decide its status.

Statuses (kept as English codes on purpose, so spreadsheet filters and
formulas work the same whatever the --lang):
  ok, missing_es, es_outdated, untranslated_es, date_unknown
"""

import re

from gapcheck.language import detect_language

# Urgent support topics: a missing or old Spanish article here means a
# Spanish-speaking customer with a money or access problem ends up calling.
HIGH_PRIORITY = {"card_lost_stolen", "account_access", "identity_verification",
                 "charge_dispute", "transfer_failed_pending"}


def priority(category):
    return "high" if category in HIGH_PRIORITY else "normal"


def swap_en_es(url):
    """/en/articles/x/ -> /es/articles/x/. None when the URL has no /en/ segment."""
    swapped, count = re.subn(r"/en(/|$)", r"/es\1", url, count=1)
    return swapped if count else None


def spanish_candidate(page):
    """(url, paired_by) in the plan's order: hreflang <link>, switcher <a hreflang>, /en/->/es/."""
    if "es" in page.hreflang:
        return page.hreflang["es"], "hreflang"
    if "es" in page.switcher:
        return page.switcher["es"], "switcher"
    guess = swap_en_es(page.url)
    return (guess, "url_pattern") if guess else (None, "")


def _row(en, status, note, es_url="", paired_by="", es=None, days=""):
    sources = []
    if en.date_source:
        sources.append(f"en={en.date_source}")
    if es is not None and es.date_source:
        sources.append(f"es={es.date_source}")
    return {
        "en_url": en.url, "en_title": en.title, "category": en.category,
        "priority": priority(en.category), "status": status,
        "es_url": es_url, "paired_by": paired_by,
        "en_date": en.modified.isoformat() if en.modified else "",
        "es_date": es.modified.isoformat() if es is not None and es.modified else "",
        "date_source": "; ".join(sources), "days_behind": days, "note": note,
    }


def compare_article(en, lookup, grace_days=0):
    """Return (row, link_issues) for one English article.

    lookup(url) returns a crawler.Fetch (status, page, skipped, hops, final_url).
    It is the crawler's rate-limited, robots-checked get(), or a dict in tests.
    """
    url, paired_by = spanish_candidate(en)
    if not url:
        return _row(en, "missing_es", ("note_no_es_no_pattern", {})), []
    found = lookup(url)
    issues = []
    if found.skipped:
        return _row(en, "date_unknown", ("note_es_not_checked", {"reason": found.skipped}),
                    url, paired_by), issues
    if paired_by != "url_pattern" and found.hops:
        issues.append({"issue": f"{paired_by}_redirect", "source": en.url, "link": url,
                       "code": found.hops[0][1], "redirect_to": found.final_url,
                       "note": ("note_redirect", {})})
    if not found.page or not (200 <= (found.status or 0) < 300):
        if paired_by == "url_pattern":
            return _row(en, "missing_es", ("note_no_es_found", {"code": found.status})), issues
        issues.append({"issue": f"broken_{paired_by}", "source": en.url, "link": url,
                       "code": found.status, "redirect_to": "", "note": ("note_broken_alt", {})})
        return _row(en, "missing_es", ("note_linked_es_error", {"code": found.status}),
                    url, paired_by), issues

    es = found.page
    es_url = found.final_url or url
    if es.lang != "es":
        return _row(en, "untranslated_es", ("note_es_not_marked", {"page_lang": es.lang or "?"}),
                    es_url, paired_by, es), issues
    if detect_language(es.text) == "en":
        return _row(en, "untranslated_es", ("note_es_in_english", {}),
                    es_url, paired_by, es), issues
    if not en.modified or not es.modified:
        which = "note_no_date_both" if not (en.modified or es.modified) else (
            "note_no_date_en" if not en.modified else "note_no_date_es")
        return _row(en, "date_unknown", (which, {}), es_url, paired_by, es), issues
    days = (en.modified - es.modified).days
    if days > grace_days:
        return _row(en, "es_outdated", ("note_es_behind", {"days": days}),
                    es_url, paired_by, es, days), issues
    return _row(en, "ok", ("", {}), es_url, paired_by, es), issues


def compare_all(articles, lookup, grace_days=0):
    rows, issues = [], []
    for en in articles:
        row, found = compare_article(en, lookup, grace_days)
        rows.append(row)
        issues.extend(found)
    return rows, issues
