# Bilingual Translation Gap Checker (EN/ES)

Checks a bilingual help center and lists the English articles whose Spanish version is missing, out of date or still in English, so a support team knows exactly what to translate first.

> **Demo scenario.** Puentara is a fictional money app for freelancers and small businesses in the US and Latin America. The demo help center runs on your own computer (127.0.0.1) and has gaps planted on purpose. The 8 English and 8 Spanish articles are placeholder content copied from my `bilingual-faq-chatbot` project. They will be replaced by the help center from a later project. They are not a writing sample.

> **Run it only on a help center you own or are allowed to audit, and check the site's terms first.** It is a polite, read-only crawler, but crawling a site without permission is still your responsibility.

## The problem

Most support teams write new help articles in English first. The Spanish version comes later, or never. When the English article changes, nobody remembers to update the Spanish one. Spanish-speaking customers find no article, or one with old steps. They open a ticket or call, and an agent answers the same question by hand. Checking every page pair by hand takes hours that nobody has.

## What it does

- **Crawls one help center politely.** It reads robots.txt first, waits at least 1 second between requests, sends a clear User-Agent, stays on the same site, stops at a page cap and only sends GET requests. Rules are in the next sections.
- **Finds the Spanish version of each English article.** It looks for an `hreflang` link in the page head, then a language switcher link (`<a hreflang="es">`), then tries the same URL with `/en/` swapped for `/es/`.
- **Gives every English article one status:**
  - `ok`: a Spanish version exists, is in Spanish and is not older than the English one.
  - `missing_es`: no Spanish version was found, or the linked one returns 404.
  - `es_outdated`: the Spanish page's date is earlier than the English page's date (with `days_behind`).
  - `untranslated_es`: the Spanish page is marked `lang="es"` but its text is still in English (or the linked page is not marked Spanish at all).
  - `date_unknown`: a date is missing on one side, or the Spanish page could not be checked. It never guesses.
- **Sets a priority from the topic.** Gaps in lost or stolen card, account access, identity verification, charge dispute and failed or pending transfer articles are **high**. Everything else is **normal**. The topic comes from `<meta name="category">` on the page.
- **Reports link problems:** broken same-site links, redirects (old address to new), broken or redirected `hreflang` and switcher links, and links it skipped because robots.txt disallows them. External links are counted, never requested.
- **Exports two CSV files** that open in Excel with accents and ñ intact (UTF-8 with BOM): `output/translation_gaps.csv` (one row per English article) and `output/link_issues.csv`. You can import them into Google Sheets.
- **Speaks English or Spanish.** `--lang es` gives a Spanish terminal summary, Spanish error messages, Spanish CSV headers and Spanish notes.
- **Runs a demo with no internet, no keys and no accounts.** `--demo` starts the bundled demo help center on 127.0.0.1, checks it and shuts it down. There is no AI step in this project.

## Quick start

You need **Python 3.11 or newer**. It was tested on Python 3.14.8 and 3.13.1 on Windows 11. Python 3.11 and 3.12 are allowed by the requirements but were not tested.

### 1. Get the code

```
git clone https://github.com/RawBud11/bilingual-translation-gap-checker.git
cd bilingual-translation-gap-checker
```

On Windows, clone into a short folder such as `C:\dev\` to avoid long-path problems.

### 2. Create a virtual environment and install

PowerShell (Windows, works in PowerShell 5.1):

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

bash (macOS, Linux, Git Bash):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

These commands call the venv's Python directly, so you don't need to activate it. On Ubuntu and WSL, `python3 -m venv` needs the `python3-venv` package.

### 3. Optional: `.env`

Not needed. This project uses no API keys and no accounts, and the checker does not read `.env`. `.env.example` only explains how to add a contact to the User-Agent with `--contact`.

### 4. Run the demo

PowerShell:

```powershell
.venv\Scripts\python check_gaps.py --demo
.venv\Scripts\python check_gaps.py --demo --lang es
```

bash:

```bash
.venv/bin/python check_gaps.py --demo
.venv/bin/python check_gaps.py --demo --lang es
```

Each run takes about 21 seconds, because it waits 1 second between its 21 requests. The CSV files go to `output/`. The port changes on every run.

To browse the demo help center yourself: `.venv\Scripts\python demo_server.py` (bash: `.venv/bin/python demo_server.py`), then open http://127.0.0.1:8000/en/. Press Ctrl+C to stop it.

### 5. Run it on your own help center

Only on a help center you own or are allowed to audit. Check the site's terms first.

```
.venv\Scripts\python check_gaps.py --url https://help.yourcompany.com/en/ --i-own-this-site --max-pages 200 --contact web-team@yourcompany.com
```

(bash: use `.venv/bin/python`.) `--contact` is optional. It adds your email or URL to the User-Agent so the site's team can reach you.

### 6. Run the tests

PowerShell:

```powershell
.venv\Scripts\python -m pytest
```

bash:

```bash
.venv/bin/python -m pytest
```

173 tests, about 15 seconds. One test waits on the real clock for about 2 seconds to prove the delay. To skip it: `-m "not slow"`.

### Saving the output to a file on Windows PowerShell 5.1

The screen output and the CSV files show Spanish correctly. But if you redirect the output in Windows PowerShell 5.1 (`> file.txt` or `| Out-File`), accents and ñ get garbled. Run this line first, in the same window:

```powershell
[Console]::OutputEncoding = [Text.Encoding]::UTF8
.venv\Scripts\python check_gaps.py --demo --lang es > demo_es.txt
```

## Usage example (real output)

Captured on 2026-11-28 on Windows 11 with Python 3.14.8. Sample data: the demo help center of Puentara, a fictional company, served on 127.0.0.1.

```
> .venv\Scripts\python check_gaps.py --demo
Demo mode: checking the bundled demo help center (Puentara, a fictional company) at http://127.0.0.1:51546/en/. No internet, no keys.
Checking http://127.0.0.1:51546/en/
User-Agent: translation-gap-checker/0.1 (+https://github.com/RawBud11/bilingual-translation-gap-checker; run by site owner)
robots.txt found (200). Delay between requests: 1.0 s.
Requests: 21 (1 robots.txt + 20 pages). Page cap: 100.
English articles checked: 8
  ok: 3 | missing_es: 2 | es_outdated: 1 | untranslated_es: 1 | date_unknown: 1
High priority (urgent topics):
  - es_outdated     I can't log in to my account
    http://127.0.0.1:51546/en/articles/cant-log-in/  (Spanish version is 148 days older than the English one)
  - missing_es      My transfer is pending or failed
    http://127.0.0.1:51546/en/articles/transfer-pending/  (Linked Spanish page returns 404)
  - missing_es      Disputing a charge
    http://127.0.0.1:51546/en/articles/dispute-charge/  (No Spanish link found and the /es/ URL returns 404)
Normal priority:
  - untranslated_es Puentara fees
    http://127.0.0.1:51546/en/articles/fees/  (Spanish page is marked lang="es" but the text is still in English)
  - date_unknown    Tax forms (1099-K, W-9, W-8BEN)
    http://127.0.0.1:51546/en/articles/tax-forms/  (The Spanish page shows no date)
Link issues: broken_hreflang 1, broken_link 1, redirect 1, robots_skipped 2
External links found: 1 (counted, never requested).
Wrote output/translation_gaps.csv and output/link_issues.csv
Open output/translation_gaps.csv in Excel or import it into Google Sheets.
Finished in 20.8 s.
```

The same run in Spanish:

```
> .venv\Scripts\python check_gaps.py --demo --lang es
Modo demo: se revisa el centro de ayuda de demostración incluido (Puentara, empresa ficticia) en http://127.0.0.1:57334/en/. Sin internet ni claves.
Revisando http://127.0.0.1:57334/en/
User-Agent: translation-gap-checker/0.1 (+https://github.com/RawBud11/bilingual-translation-gap-checker; run by site owner)
Se encontró robots.txt (200). Pausa entre solicitudes: 1.0 s.
Solicitudes: 21 (1 de robots.txt + 20 de páginas). Límite de páginas: 100.
Artículos en inglés revisados: 8
  ok: 3 | missing_es: 2 | es_outdated: 1 | untranslated_es: 1 | date_unknown: 1
Prioridad alta (temas urgentes):
  - es_outdated     I can't log in to my account
    http://127.0.0.1:57334/en/articles/cant-log-in/  (La versión en español está 148 días atrasada respecto a la versión en inglés)
  - missing_es      My transfer is pending or failed
    http://127.0.0.1:57334/en/articles/transfer-pending/  (La página en español enlazada responde 404)
  - missing_es      Disputing a charge
    http://127.0.0.1:57334/en/articles/dispute-charge/  (No hay enlace en español y la URL con /es/ responde 404)
Prioridad normal:
  - untranslated_es Puentara fees
    http://127.0.0.1:57334/en/articles/fees/  (La página en español está marcada lang="es", pero el texto sigue en inglés)
  - date_unknown    Tax forms (1099-K, W-9, W-8BEN)
    http://127.0.0.1:57334/en/articles/tax-forms/  (La página en español no muestra fecha)
Problemas de enlaces: broken_hreflang 1, broken_link 1, redirect 1, robots_skipped 2
Enlaces externos encontrados: 1 (contados, nunca solicitados).
Se guardaron output/translation_gaps.csv y output/link_issues.csv
Revisa output/translation_gaps.csv en Excel o impórtalo en Google Sheets.
Terminó en 20.9 s.
```

The article titles stay in English because they come from the English pages. The status codes (`ok`, `missing_es`...) also stay in English on purpose, in both languages, so spreadsheet filters and formulas work the same for everyone.

Two rows of `output/translation_gaps.csv` from the Spanish run (Spanish headers, real output, sample data):

```
URL en inglés,Título en inglés,Categoría,Prioridad,Estado,URL en español,Emparejado por,Fecha EN,Fecha ES,Fuente de la fecha,Días de atraso,Nota
http://127.0.0.1:57334/en/articles/cant-log-in/,I can't log in to my account,account_access,high,es_outdated,http://127.0.0.1:57334/es/articles/no-puedo-iniciar-sesion/,switcher,2026-11-10,2026-06-15,en=meta; es=meta,148,La versión en español está 148 días atrasada respecto a la versión en inglés
http://127.0.0.1:57334/en/articles/dispute-charge/,Disputing a charge,charge_dispute,high,missing_es,,,2026-10-12,,en=meta,,No hay enlace en español y la URL con /es/ responde 404
```

And `output/link_issues.csv` from the same Spanish run:

```
Problema,Página donde aparece,Enlace,Código HTTP,Redirige a,Nota
robots_skipped,http://127.0.0.1:57334/en/,http://127.0.0.1:57334/en/internal/agent-notes/,,,"Bloqueado por robots.txt, no se solicitó"
robots_skipped,http://127.0.0.1:57334/es/,http://127.0.0.1:57334/en/internal/agent-notes/,,,"Bloqueado por robots.txt, no se solicitó"
redirect,http://127.0.0.1:57334/en/articles/app-not-loading/,http://127.0.0.1:57334/en/articles/old-fees/,301,http://127.0.0.1:57334/en/articles/fees/,Redirige; actualiza el enlace a la nueva dirección
broken_link,http://127.0.0.1:57334/en/articles/app-not-loading/,http://127.0.0.1:57334/en/articles/fees-2024/,404,,Enlace roto; corrígelo o quítalo
broken_hreflang,http://127.0.0.1:57334/en/articles/transfer-pending/,http://127.0.0.1:57334/es/articles/transferencia-pendiente/,404,,El enlace a la página en español está roto
```

![translation_gaps.csv from the demo run, shown as a colored table](docs/screenshot.png)

*`output/translation_gaps.csv` from a real `--demo` run, rendered as an HTML table with one color per status. It is not a screenshot of Excel. Sample data from the fictional Puentara demo site.*

On the demo site, the end-to-end test (`tests/test_end_to_end.py`) checks that all 8 English articles get the status written in `demo_site/expected.csv` (5 planted gaps and 3 articles that are fine) and that all 5 expected link issues are reported, nothing more. That is a result on synthetic sample data, not on a real help center.

## How it works

`check_gaps.py` reads the options and refuses bad ones before any network call. `gapcheck/crawler.py` reads robots.txt, then visits same-site pages one at a time, breadth first, from the start URL. `gapcheck/pages.py` reads each page: language, title, category, Spanish links, date and links. `gapcheck/compare.py` pairs each English article with its Spanish version and decides the status and priority. `gapcheck/report.py` holds every English and Spanish message and writes the CSV files.

```
start URL -> robots.txt -> crawl same-site pages (1 per second, GET only)
          -> read each page -> pair EN with ES -> status + priority
          -> translation_gaps.csv + link_issues.csv + summary (EN or ES)
```

### How it decides

- **What counts as an English article:** a page with `lang="en"` (or `/en/` in its URL when `lang` is missing) that has an `<article>` element. Index pages have no `<article>`, so they are crawled for links but not reported.
- **Page language:** the `<html lang>` value (`es-419` counts as `es`), or `/en/` or `/es/` in the URL.
- **Finding the Spanish version, in this order:** `hreflang` link in the head (`paired_by=hreflang`), language switcher link (`switcher`), same URL with `/en/` swapped for `/es/` (`url_pattern`, checked with one more polite request). The CSV shows which one it used.
- **Dates, first match wins:** `<meta property="article:modified_time">`, then `<time itemprop="dateModified" datetime="...">`, then the HTTP `Last-Modified` header. The `date_source` column says which one (`meta`, `time` or `http`). Dates with a time zone are converted to UTC before comparing. If the Spanish date is earlier than the English date by more than `--grace-days` (default 0), the status is `es_outdated`.
- **Still in English:** the Spanish page's main text is run through a small word counter (common English and Spanish words, plus accents and ñ). If it reads as English, the status is `untranslated_es`.
- **Priority:** from `<meta name="category">`. A page without it gets category `unknown` and normal priority.

### What it can't detect

- Content that changed without the date changing.
- Partial translations (a page that is half English, half Spanish is not flagged).
- Translation quality.
- Pages that need JavaScript to show their content.
- Articles behind a login.
- Spanish-only pages with no English source.
- Languages other than English and Spanish.
- One-way `hreflang` errors (English points to Spanish but Spanish does not point back).
- Sitemap `lastmod` dates are not read.

## Crawler rules (safety)

Every rule below has an automated test.

### robots.txt policy

| robots.txt answer | What the checker does | Why |
|---|---|---|
| **200** | Reads the rules and follows them. It uses the group for its own name (`translation-gap-checker`) or, if none, the `*` group. The longest matching rule wins; on a tie, Allow wins. `*` and `$` work. | This follows RFC 9309. The matching is in `gapcheck/robots.py`, not Python's `urllib.robotparser`, because on Python 3.11 to 3.13 that module uses the first matching rule instead of the longest and does not understand `*` or `$`. It could allow pages a site had blocked. |
| **404, 410** (and other 4xx except below) | Crawls with the default limits and says "No robots.txt found (404); crawling with default limits." | The site published no rules (RFC 9309 allows crawling). |
| **401, 403** | **Stops.** No pages are requested. Exit code 2. | Stricter than RFC 9309 on purpose. If the site won't show its rules, this tool doesn't crawl it. |
| **429, 5xx, timeout, connection error** | **Stops.** No pages are requested. Exit code 2. | The site is busy or down. Try again later. |
| **Redirect** | Follows up to 5 redirects on the same site. A redirect to another site, or more than 5, stops the run. | The rules must come from the site being checked. |
| **Crawl-delay** | Used when it is longer than the current delay. Fractions work (1.5 means 1.5 seconds). | A site can ask for slower crawling, never faster than 1 per second. |

### Other rules

- **At least 1 second between any two requests**, including robots.txt and redirect hops. The gap is measured from the end of one request to the start of the next. `--delay` can raise it (1 to 60 seconds). Anything under 1 is refused:

  ```
  > .venv\Scripts\python check_gaps.py --demo --delay 0.2
  Not started: --delay 0.2 is too low. The minimum is 1 second between requests; use --delay 1 or more.
  ```

- **Clear User-Agent:** `translation-gap-checker/0.1 (+https://github.com/RawBud11/bilingual-translation-gap-checker; run by site owner)`, plus `; contact: ...` if you use `--contact`.
- **Same site only:** same scheme, host and port as the start URL. `www.` counts as a different host. Links to other sites are counted, never requested. Redirects to another site are not followed.
- **Page cap:** `--max-pages`, default 100, from 1 to 1000. Redirect hops and `/es/` checks count toward it. If the cap is reached, the summary says so.
- **Read only:** GET requests only. It never sends forms and never logs in.
- **Non-local URLs need `--i-own-this-site`.** Without it, the run stops before any request:

  ```
  > .venv\Scripts\python check_gaps.py --url https://help.example.com/en/
  Not started: help.example.com is not this computer. Add --i-own-this-site to confirm you own this help center or are allowed to audit it, and check the site's terms first. No requests were made.
  ```

  ```
  > .venv\Scripts\python check_gaps.py --url https://help.example.com/en/ --lang es
  No se inició: help.example.com no es este equipo. Agrega --i-own-this-site para confirmar que el centro de ayuda es tuyo o que tienes permiso de auditarlo, y revisa antes los términos del sitio. No se hizo ninguna solicitud.
  ```

  The flag is a deliberate extra step, not proof of ownership. The tool can't check who owns a site. That is your responsibility.

- **"Nothing was checked":** if robots.txt blocks the start URL, or the start URL fails, returns an error code or is not an HTML page, the checker prints "Nothing was checked: ..." with the reason, writes no CSV files and exits with code 2. If it finds no English articles, it says so and writes no CSV files.
- **Exit codes:** 0 when the check finished. 2 when it did not start (bad options, missing `--i-own-this-site`, busy port) or was stopped by robots.txt or a failing start URL.

## Support rules it follows

- Urgent topics first. Gaps in lost or stolen card, account access, identity verification, disputes and failed transfers are marked high priority, because a Spanish-speaking customer with a money or access problem who finds no article ends up calling.
- It reports; a person decides. The tool changes nothing on the site. Someone on the team reads the CSV and decides what to translate or fix.
- It never guesses a date. If a date is missing, the row says `date_unknown` and explains which page has no date.

## Limitations and next steps

- Limits: everything in "What it can't detect" above. Also, one site per run, one page at a time, and no JavaScript rendering. Only English and Spanish.
- A real help center needs `lang` attributes and `<article>` elements in its pages, and `<meta name="category">` for priorities. If yours is built differently, the page reader in `gapcheck/pages.py` is the part to adapt.
- Tested on Windows 11 with Python 3.14.8 and 3.13.1 only.
- Ideas for next steps: read sitemap `lastmod` as another date; list Spanish-only pages with no English source; write straight to Google Sheets instead of importing the CSV; show which pairing method a site mostly uses, to suggest adding `hreflang`; replace the placeholder articles with the real help-center content from a later project.

## Sample data

All sample data is fictional. Puentara is a fictional company. The demo help center in `demo_site/` is generated by `make_demo_site.py` from the placeholder articles in `kb/`, with fixed dates and planted gaps listed in `demo_site/expected.csv`. No real company, customer or bank data is used.

## How this was built

Built with AI-assisted development tools; I planned, reviewed and tested it.

## License

MIT. See [LICENSE](LICENSE).
