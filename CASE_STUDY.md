# Case study: finding the Spanish help articles that fell behind

> **Demo scenario. Puentara is a fictional company.** Everything below runs on a demo help center on my own computer, with sample data and gaps planted on purpose. The articles are placeholder content, not a writing sample.

## 1. The situation

Puentara is a money app for freelancers and small businesses with customers in the US and Latin America. Its help center has articles in English and Spanish: lost cards, login problems, identity checks, pending transfers, disputes, fees, tax forms and app bugs.

The team writes and updates articles in English first. The Spanish versions are supposed to follow.

## 2. The problem and what it costs

Sometimes the Spanish version never gets written. Sometimes the English article changes and the Spanish one keeps the old steps. Sometimes someone creates the Spanish page and forgets to translate the text.

Nobody notices, because the people who would notice are the customers. A Spanish-speaking customer who can't log in finds instructions that no longer match the app. They open a ticket or call. An agent explains the same steps by hand, again, for every customer who reads that page. In the worst cases, the topic is a lost card or a disputed charge, and the customer is already stressed.

Checking every page pair by hand means opening two tabs per article, comparing dates and reading both versions. On a help center of a few hundred articles, that is days of work, and it is out of date the next week.

## 3. The solution

Someone on the support or content team runs one command. A minute or a few minutes later (it waits at least one second between pages, on purpose), they have:

- a short summary on screen, in English or Spanish, with the urgent gaps first;
- a spreadsheet with one row per English article: is there a Spanish version, is it older, is it still in English, and how many days behind it is;
- a second spreadsheet with broken links, old links that redirect, and pages it skipped because the site's robots.txt asks crawlers to stay out.

The team opens the CSV in Excel or Google Sheets, sorts by priority and starts translating from the top. Nothing on the site is changed by the tool. People decide what to fix.

## 4. What was built

- A command-line tool in Python, with two small libraries: httpx for web requests and BeautifulSoup for reading pages.
- A polite, read-only crawler: it follows robots.txt, waits at least 1 second between requests, says who it is in the User-Agent, stays on one site, has a page cap and only reads pages.
- A small demo help center for the fictional Puentara, served on 127.0.0.1, so anyone can try it with no internet and no accounts.
- English and Spanish messages, CSV headers and notes.
- 173 automated tests, including one for every crawler rule.

## 5. What the demo shows

Sample data, from a real run on the demo help center:

- 8 English articles checked with 21 requests (1 for robots.txt, 20 for pages), in about 21 seconds.
- 3 articles are fine. 5 have a gap:
  - "I can't log in": the Spanish version is 148 days older than the English one. High priority.
  - "My transfer is pending or failed": the English page links to a Spanish page that returns 404. High priority.
  - "Disputing a charge": no Spanish page at all. High priority.
  - "Puentara fees": the Spanish page is marked as Spanish, but the text is still English.
  - "Tax forms": the Spanish page shows no date, so the tool says it can't tell instead of guessing.
- 5 link issues: 1 broken link, 1 link that redirects to a new address, 1 broken link to a Spanish page, and 2 links to an internal page that robots.txt blocks (never requested).
- 1 external link, counted and never requested.

The gaps were planted on purpose. An automated test checks that the tool finds every planted gap on this sample data and reports nothing extra. That is a test on synthetic data, not a result from a real company.

## 6. How this would work for a real client

- **Your help center.** I'd point it at your English help-center URL, with your permission, and check your site's terms and robots.txt first. If your help center is on Zendesk, Help Scout, Intercom or a custom site, I'd check how its pages mark the language, the date and the Spanish link, and adapt the page reader if needed.
- **Your topics.** I'd map your article categories to "high" and "normal" priority, so the urgent topics for your customers come first.
- **Your schedule.** It runs once, as an audit. It could also be set to run every week (for example with Windows Task Scheduler or cron), so new gaps show up before customers find them. That part is not built yet.
- **Your spreadsheet.** The CSV imports into Google Sheets today. Writing straight into a shared sheet is a possible next step.
- **The translation itself.** The tool gives the to-do list. I can also write or review the Spanish articles, in neutral Latin American Spanish and in your brand's tone.
