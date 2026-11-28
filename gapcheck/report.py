"""All user-facing text (EN and ES), the two CSV exports and the terminal summary.

Every string lives in STRINGS so the Spanish can be reviewed in one place.
Status codes (ok, missing_es, ...) stay in English on purpose: they are
values for spreadsheet filters, not prose.
"""

import csv
from collections import Counter

STRINGS = {
    "en": {
        "demo_mode": "Demo mode: checking the bundled demo help center (Puentara, a fictional company) at {url}. No internet, no keys.",
        "start": "Checking {url}\nUser-Agent: {ua}",
        "robots_found": "robots.txt found ({code}). Delay between requests: {delay:.1f} s.",
        "robots_not_found": "No robots.txt found ({code}); crawling with default limits. Delay between requests: {delay:.1f} s.",
        "robots_timeout": "Stopped: robots.txt at {url} did not answer in time. Try again later; nothing else was requested.",
        "robots_unreachable": "Stopped: could not connect to {url} ({detail}). Check the URL and your connection; nothing else was requested.",
        "robots_offsite_redirect": "Stopped: robots.txt redirects to another site ({url}). This tool only reads rules from the site it checks; nothing else was requested.",
        "robots_too_many_redirects": "Stopped: robots.txt redirected more than {max} times. Fix the redirect on the site and try again; nothing else was requested.",
        "robots_forbidden": "Stopped: robots.txt returned {code}. If the site won't show its rules, this tool doesn't crawl it. No pages were requested.",
        "robots_server_error": "Stopped: robots.txt returned a server error ({code}). Try again later; no pages were requested.",
        "need_own_flag": "Not started: {host} is not this computer. Add --i-own-this-site to confirm you own this help center or are allowed to audit it, and check the site's terms first. No requests were made.",
        "delay_too_low": "Not started: --delay {delay} is too low. The minimum is {min:.0f} second between requests; use --delay 1 or more.",
        "max_pages_invalid": "Not started: --max-pages must be between 1 and {max}. You gave {value}.",
        "grace_invalid": "Not started: --grace-days can't be negative. Use 0 or more.",
        "bad_url": "Not started: {url} is not a web address. Use a full URL such as https://help.yourcompany.com/en/",
        "demo_and_url": "Not started: use --demo or --url, not both.",
        "delay_out_of_range": "Not started: --delay must be a number of seconds from 1 to {max:.0f}. You gave {delay}.",
        "contact_invalid": "Not started: --contact must be plain text without accents, line breaks or parentheses, up to 100 characters. Example: --contact web-team@yourcompany.com",
        "robots_rate_limited": "Stopped: robots.txt returned {code} (too many requests). Wait and try again later; no pages were requested.",
        "nothing_checked": "Nothing was checked: {why}.",
        "why_start_blocked": "robots.txt blocks the start URL {url}",
        "why_start_error": "the start URL {url} could not be fetched ({reason})",
        "why_start_status": "the start URL {url} returned {code}",
        "why_start_not_html": "the start URL {url} is not an HTML page",
        "why_no_articles": "no English articles were found. An article needs lang=\"en\" (or /en/ in its URL) and an <article> element",
        "bad_links": "Malformed links skipped: {n} (could not be read, never requested).",
        "port_busy": "Not started: port {port} is already in use. Pick another --port or leave it out to use any free port.",
        "requests": "Requests: {total} ({robots} robots.txt + {pages} pages). Page cap: {cap}.",
        "cap_reached": "Page cap of {cap} reached: some pages were not checked. Raise it with --max-pages (up to 1000).",
        "articles_checked": "English articles checked: {n}",
        "high_gaps": "High priority (urgent topics):",
        "other_gaps": "Normal priority:",
        "no_gaps": "No translation gaps found.",
        "link_issues": "Link issues: {counts}",
        "no_link_issues": "Link issues: none",
        "external": "External links found: {n} (counted, never requested).",
        "wrote": "Wrote {gaps} and {links}",
        "next_step": "Open {gaps} in Excel or import it into Google Sheets.",
        "finished": "Finished in {seconds:.1f} s.",
        "note_robots_skipped": "Blocked by robots.txt, not requested",
        "note_redirect": "Redirects; update the link to the new address",
        "note_broken": "Broken link; fix or remove it",
        "note_fetch_problem": "Could not check this link ({reason})",
        "note_broken_alt": "The link to the Spanish page is broken",
        "note_no_es_no_pattern": "No Spanish link and no /en/ in the URL to guess one",
        "note_no_es_found": "No Spanish link found and the /es/ URL returns {code}",
        "note_linked_es_error": "Linked Spanish page returns {code}",
        "note_es_not_checked": "Spanish page not checked ({reason})",
        "note_es_not_marked": "Linked Spanish page is marked lang=\"{page_lang}\"",
        "note_es_in_english": "Spanish page is marked lang=\"es\" but the text is still in English",
        "note_no_date_both": "Neither page shows a date",
        "note_no_date_en": "The English page shows no date",
        "note_no_date_es": "The Spanish page shows no date",
        "note_es_behind": "Spanish version is {days} days older than the English one",
        "reason_robots": "blocked by robots.txt", "reason_offsite": "on another site",
        "reason_cap": "page cap reached", "reason_redirect_offsite": "redirects to another site",
        "reason_too_many_redirects": "too many redirects", "reason_error": "connection error",
        "csv_gaps": ["EN URL", "EN title", "Category", "Priority", "Status", "ES URL", "Paired by",
                     "EN date", "ES date", "Date source", "Days behind", "Note"],
        "csv_links": ["Issue", "Found on page", "Link", "HTTP status", "Redirects to", "Note"],
    },
    "es": {
        "demo_mode": "Modo demo: se revisa el centro de ayuda de demostración incluido (Puentara, empresa ficticia) en {url}. Sin internet ni claves.",
        "start": "Revisando {url}\nUser-Agent: {ua}",
        "robots_found": "Se encontró robots.txt ({code}). Pausa entre solicitudes: {delay:.1f} s.",
        "robots_not_found": "No se encontró robots.txt ({code}); se rastrea con los límites predeterminados. Pausa entre solicitudes: {delay:.1f} s.",
        "robots_timeout": "Se detuvo: robots.txt en {url} no respondió a tiempo. Inténtalo más tarde; no se pidió nada más.",
        "robots_unreachable": "Se detuvo: no se pudo conectar con {url} ({detail}). Revisa la URL y tu conexión; no se pidió nada más.",
        "robots_offsite_redirect": "Se detuvo: robots.txt redirige a otro sitio ({url}). Esta herramienta solo lee las reglas del sitio que revisa; no se pidió nada más.",
        "robots_too_many_redirects": "Se detuvo: robots.txt redirigió más de {max} veces. Corrige la redirección en el sitio e inténtalo de nuevo; no se pidió nada más.",
        "robots_forbidden": "Se detuvo: robots.txt respondió {code}. Si el sitio no muestra sus reglas, esta herramienta no lo rastrea. No se pidió ninguna página.",
        "robots_server_error": "Se detuvo: robots.txt respondió con un error del servidor ({code}). Inténtalo más tarde; no se pidió ninguna página.",
        "need_own_flag": "No se inició: {host} no es este equipo. Agrega --i-own-this-site para confirmar que el centro de ayuda es tuyo o que tienes permiso de auditarlo, y revisa antes los términos del sitio. No se hizo ninguna solicitud.",
        "delay_too_low": "No se inició: --delay {delay} es demasiado bajo. El mínimo es {min:.0f} segundo entre solicitudes; usa --delay 1 o más.",
        "max_pages_invalid": "No se inició: --max-pages debe estar entre 1 y {max}. Escribiste {value}.",
        "grace_invalid": "No se inició: --grace-days no puede ser negativo. Usa 0 o más.",
        "bad_url": "No se inició: {url} no es una dirección web. Usa una URL completa, por ejemplo https://help.yourcompany.com/en/",
        "demo_and_url": "No se inició: usa --demo o --url, no los dos.",
        "delay_out_of_range": "No se inició: --delay debe ser un número de segundos entre 1 y {max:.0f}. Escribiste {delay}.",
        "contact_invalid": "No se inició: --contact debe ser texto simple, sin tildes, saltos de línea ni paréntesis, de hasta 100 caracteres. Ejemplo: --contact web-team@yourcompany.com",
        "robots_rate_limited": "Se detuvo: robots.txt respondió {code} (demasiadas solicitudes). Espera e inténtalo más tarde; no se pidió ninguna página.",
        "nothing_checked": "No se revisó nada: {why}.",
        "why_start_blocked": "robots.txt bloquea la URL de inicio {url}",
        "why_start_error": "no se pudo obtener la URL de inicio {url} ({reason})",
        "why_start_status": "la URL de inicio {url} respondió {code}",
        "why_start_not_html": "la URL de inicio {url} no es una página HTML",
        "why_no_articles": "no se encontraron artículos en inglés. Un artículo necesita lang=\"en\" (o /en/ en la URL) y un elemento <article>",
        "bad_links": "Enlaces mal formados omitidos: {n} (no se pudieron leer, nunca se solicitaron).",
        "port_busy": "No se inició: el puerto {port} ya está en uso. Elige otro --port o quítalo para usar cualquier puerto libre.",
        "requests": "Solicitudes: {total} ({robots} de robots.txt + {pages} de páginas). Límite de páginas: {cap}.",
        "cap_reached": "Se alcanzó el límite de {cap} páginas: algunas no se revisaron. Súbelo con --max-pages (hasta 1000).",
        "articles_checked": "Artículos en inglés revisados: {n}",
        "high_gaps": "Prioridad alta (temas urgentes):",
        "other_gaps": "Prioridad normal:",
        "no_gaps": "No se encontraron brechas de traducción.",
        "link_issues": "Problemas de enlaces: {counts}",
        "no_link_issues": "Problemas de enlaces: ninguno",
        "external": "Enlaces externos encontrados: {n} (contados, nunca solicitados).",
        "wrote": "Se guardaron {gaps} y {links}",
        "next_step": "Revisa {gaps} en Excel o impórtalo en Google Sheets.",
        "finished": "Terminó en {seconds:.1f} s.",
        "note_robots_skipped": "Bloqueado por robots.txt, no se solicitó",
        "note_redirect": "Redirige; actualiza el enlace a la nueva dirección",
        "note_broken": "Enlace roto; corrígelo o quítalo",
        "note_fetch_problem": "No se pudo revisar este enlace ({reason})",
        "note_broken_alt": "El enlace a la página en español está roto",
        "note_no_es_no_pattern": "No hay enlace en español ni /en/ en la URL para deducirlo",
        "note_no_es_found": "No hay enlace en español y la URL con /es/ responde {code}",
        "note_linked_es_error": "La página en español enlazada responde {code}",
        "note_es_not_checked": "No se revisó la página en español ({reason})",
        "note_es_not_marked": "La página en español enlazada está marcada lang=\"{page_lang}\"",
        "note_es_in_english": "La página en español está marcada lang=\"es\", pero el texto sigue en inglés",
        "note_no_date_both": "Ninguna de las dos páginas muestra fecha",
        "note_no_date_en": "La página en inglés no muestra fecha",
        "note_no_date_es": "La página en español no muestra fecha",
        "note_es_behind": "La versión en español está {days} días atrasada respecto a la versión en inglés",
        "reason_robots": "bloqueada por robots.txt", "reason_offsite": "está en otro sitio",
        "reason_cap": "se alcanzó el límite de páginas", "reason_redirect_offsite": "redirige a otro sitio",
        "reason_too_many_redirects": "demasiadas redirecciones", "reason_error": "error de conexión",
        "csv_gaps": ["URL en inglés", "Título en inglés", "Categoría", "Prioridad", "Estado",
                     "URL en español", "Emparejado por", "Fecha EN", "Fecha ES",
                     "Fuente de la fecha", "Días de atraso", "Nota"],
        "csv_links": ["Problema", "Página donde aparece", "Enlace", "Código HTTP", "Redirige a", "Nota"],
    },
}

GAP_FIELDS = ["en_url", "en_title", "category", "priority", "status", "es_url", "paired_by",
              "en_date", "es_date", "date_source", "days_behind", "note"]
LINK_FIELDS = ["issue", "source", "link", "code", "redirect_to", "note"]


def t(lang, key, **params):
    """Look up a message and fill in its {placeholders}. Skip reasons are translated too."""
    if "reason" in params:
        params["reason"] = STRINGS[lang].get(f"reason_{params['reason']}", params["reason"])
    text = STRINGS[lang][key]
    return text.format(**params) if params else text


def note_text(lang, note):
    key, params = note
    return t(lang, key, **params) if key else ""


def _table(header, rows, fields, lang):
    return [header] + [[note_text(lang, row[k]) if k == "note" else row[k] for k in fields]
                       for row in rows]


def gaps_table(rows, lang="en"):
    return _table(STRINGS[lang]["csv_gaps"], rows, GAP_FIELDS, lang)


def links_table(issues, lang="en"):
    return _table(STRINGS[lang]["csv_links"], issues, LINK_FIELDS, lang)


def write_table(path, table):
    """Write rows that are already built, so an error can't leave a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig adds the BOM that Excel needs to show accents and ñ correctly.
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(table)


def write_gaps_csv(path, rows, lang="en"):
    write_table(path, gaps_table(rows, lang))


def write_links_csv(path, issues, lang="en"):
    write_table(path, links_table(issues, lang))


def summary(lang, rows, issues, external_count, gaps_path, links_path):
    """The part of the terminal summary that comes after the crawl."""
    lines = [t(lang, "articles_checked", n=len(rows))]
    counts = Counter(r["status"] for r in rows)
    order = ["ok", "missing_es", "es_outdated", "untranslated_es", "date_unknown"]
    lines.append("  " + " | ".join(f"{s}: {counts.get(s, 0)}" for s in order))
    gaps = [r for r in rows if r["status"] != "ok"]
    if not gaps:
        lines.append(t(lang, "no_gaps"))
    for level, key in (("high", "high_gaps"), ("normal", "other_gaps")):
        group = [r for r in gaps if r["priority"] == level]
        if group:
            lines.append(t(lang, key))
            for r in group:
                lines.append(f"  - {r['status']:<15} {r['en_title']}")
                lines.append(f"    {r['en_url']}  ({note_text(lang, r['note'])})")
    issue_counts = Counter(i["issue"] for i in issues)
    if issue_counts:
        lines.append(t(lang, "link_issues", counts=", ".join(
            f"{k} {v}" for k, v in sorted(issue_counts.items()))))
    else:
        lines.append(t(lang, "no_link_issues"))
    lines.append(t(lang, "external", n=external_count))
    lines.append(t(lang, "wrote", gaps=gaps_path, links=links_path))
    lines.append(t(lang, "next_step", gaps=gaps_path))
    return "\n".join(lines)
