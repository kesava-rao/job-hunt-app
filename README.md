# Job Hunt

[![tests](https://github.com/kesava-rao/job-hunt-app/actions/workflows/tests.yml/badge.svg)](https://github.com/kesava-rao/job-hunt-app/actions/workflows/tests.yml) [![live sources](https://github.com/kesava-rao/job-hunt-app/actions/workflows/live.yml/badge.svg)](https://github.com/kesava-rao/job-hunt-app/actions/workflows/live.yml)

A job board that runs on your own laptop. It collects fresher-level tech jobs from about a dozen sources and removes duplicates. It ranks each job against your skills with a score you can read part by part, writes an apply kit for each one, and tracks your applications. A browser extension fills in application forms from your profile.

**Stack:** Python, FastAPI, SQLite, vanilla JavaScript, Chrome extension (Manifest V3), pytest, GitHub Actions. Claude API is optional, for tailored cover notes.

![Discover: jobs ranked by match](docs/screenshots/discover.png)

## Why

Searching LinkedIn, Naukri, Indeed and company careers pages one by one, with the same filters each time, takes hours a week. Most results are senior roles, other cities or non-engineering jobs. This app runs every search in one go and drops what a fresher can't apply to. It puts the best matches first and shows **why** each job scored what it did.

## What it does

| Tab | |
|---|---|
| **Discover** | New jobs, best match first, filtered by city, source and minimum match. Each one can be shortlisted, marked applied or skipped |
| **Apply kit** | The score breakdown, the skills the posting mentions that you have and those you don't, your two most relevant projects, a cover note and filled-in answers to common questions |
| **Pipeline** | Shortlisted → applied → interview → offer, with follow-up dates. Exports to CSV |
| **My profile** | Skills (strong, working or familiar, with aliases), projects, education and preferences. Matching and autofill both use it |
| **More sites** | Ready-made searches for sites that need a login (LinkedIn, Naukri, Wellfound, Cutshort, Instahyre and more), built from your roles and cities |
| **Fetch jobs** | Runs the collectors in the background, with a live log |

| Apply kit, with the score broken down | Application pipeline |
|---|---|
| ![apply kit](docs/screenshots/apply-kit.png) | ![pipeline](docs/screenshots/pipeline.png) |

## How it works

```
 JobSpy / python-job-scraper ─┐   Indeed, LinkedIn, Naukri, Glassdoor (5 terms x 5 places)
 Greenhouse / Lever / Ashby  ─┤   44 companies' public careers feeds
 Remotive, RemoteOK,         ─┤   remote roles open to India or worldwide
 Himalayas, Jobicy            │
 Hacker News "Who is hiring" ─┘   top-level posts that mention India or worldwide remote
              │
              ▼
   make_job()  one record format · drop senior / non-tech / wrong-country · strip HTML
              │
              ▼
   SQLite      id = hash(title + company): the same job from 3 sites is stored once and lists all 3 sources
              │
              ▼
   matcher     score 0-100 + breakdown · gaps · best projects · cover note   ─▶   FastAPI JSON API ─▶ page + extension
```

- **One rule set.** Every source goes through the same filters ([filters.py](src/jobhunt/filters.py)), so a listing is judged the same way wherever it was found.
- **Each source can fail on its own.** Boards rate-limit, feeds go down and sites change their pages. A failing search or company is logged and skipped, and the run carries on.
- **Fetching runs in a background thread** and saves every 50 jobs. A lock stops a double click from starting two runs, and the page polls the log.

### The match score

A plain sum of points, so every number on screen can be explained ([matcher.py](src/jobhunt/matcher.py)):

| Part | Points |
|---|---|
| Skills | up to **+60**: each profile skill (or alias) found in the title counts double, in the text once, weighted strong 3, working 2, familiar 1 |
| Role | **+15** if the title has a preferred-role word (python, backend, ai, ml, llm…) |
| Fresher | **+10** for fresher, junior, new grad or intern, or a posting that asks for 0–1 years |
| Location | **+10** for a preferred city, or remote if you accept remote |
| Experience | **−15 / −30** if the posting asks for 2 / 3+ years (only numbers tied to "experience" count) |
| Level | **−20** for level-II titles (Engineer II, SDE-2) |

## Results

Two separate random samples of 100 real collected jobs, each labelled relevant or not before scoring, against a [written rubric](eval/README.md). One sample was used to find and fix mistakes. The other was labelled only after the code was frozen, and these numbers come from it:

| Ordering | Relevant in top 10 | Relevant in top 20 | Avg precision | AUC |
|---|---|---|---|---|
| **Match score** | **7** | **12** | **0.60** | **0.67** |
| First version's keyword score | 4 | 10 | 0.44 | 0.53 |
| Newest first | 3 | 7 | 0.39 | 0.40 |
| Random order | 3 | 6 | 0.38 | 0.45 |

42% of the listings that pass the filters are relevant, so the top 10 holds about 1.7× that share. The filters dropped 3 listings, all irrelevant, and no relevant one. The evaluation itself also found two problems that were then fixed: experience stated only in the description was ignored (a "5+ years" posting scored 95/100), and Hacker News posts lost their line breaks (whole paragraphs became job titles). Details, the rubric and the remaining mistakes are in [eval/README.md](eval/README.md).

## Security

The server only listens on `127.0.0.1`, but a web page open in another tab can still send requests to it. Three guards cover that ([app.py](src/jobhunt/app.py)):

- **Host check (DNS rebinding).** A malicious site can point its own domain at 127.0.0.1. Requests not addressed to `127.0.0.1` or `localhost` are refused.
- **Cross-site writes.** Requests other than GET with a foreign `Origin`, or `Sec-Fetch-Site: cross-site`, get `403`, so no other site can change your profile or tracker.
- **CSV injection.** Exported cells that start with `=`, `+`, `-` or `@` are prefixed so Excel shows them as text and doesn't run them.

The extension only reads `/api/autofill`, fills empty fields and **never submits** a form.

## Use it yourself

You need **Python 3.11 or newer** ([python.org](https://www.python.org/downloads/)) and Chrome or Edge for the autofill extension. Python 3.13 is best: the python-job-scraper source is only published for 3.13, so on older versions it is hidden and JobSpy covers the same boards. It works out of the box for fresher tech roles in India. Change the cities, roles and search terms to suit yourself.

### 1. Install and start

```bash
git clone https://github.com/kesava-rao/job-hunt-app.git
cd job-hunt-app
```

- **Windows:** double-click `start.bat`.
- **macOS / Linux:** run `./start.sh`.

The first start creates a private Python environment in `.venv` (about a minute). Then it opens http://127.0.0.1:8000. Keep the window open while you use the site, and close it to stop the app. Later starts take a couple of seconds.

The scripts choose the newest Python 3.11+ installed, even if an older `python` comes first on your PATH. To use another port, set `PORT=8010` before starting, but note that the extension expects 8000.

### 2. First steps

1. **My profile:** replace the demo person with your own details, skills, projects and preferences, then **Save**. A banner reminds you until you do. Matching and autofill both use this profile, so the more skills and aliases you add, the better the ranking.
2. **Fetch jobs:** set your search terms and cities, then click **Fetch jobs now**. The free feeds take about a minute. The job boards take 5–10 minutes.
3. **Discover:** work through the best matches. **Apply kit** gives you the pitch and answers, and **Applied** sets a follow-up 5 days later.
4. **Autofill extension:** open `chrome://extensions` (or `edge://extensions`), turn on **Developer mode**, click **Load unpacked** and choose the `extension` folder. On an application form, click the extension icon, then **Fill this page**. Check every field before you submit. It fills, it never submits, and it lists the required fields it couldn't fill.
5. **Optional, Tailor with Claude:** set `ANTHROPIC_API_KEY` and restart. The Apply kit can then write a cover note and answers to the form's own questions, using only facts from your profile. Each request costs a few cents on your API account.

### Your data

- **Where it lives:** everything is in `data/` and never leaves your machine: `jobhunt.db` (jobs, applications, profile), `config.json` (search settings) and `profile.json` (optional starting profile). Git ignores the folder.
- **Backups:** a backup is made every day the app starts and after each fetch, in `data/backups/`. The newest 7 are kept. To restore one, stop the app and copy a backup over `data/jobhunt.db`.
- **If a settings file is damaged:** a hand-edited `config.json` or `profile.json` with a typo doesn't stop the app. It's renamed to `*.broken-<time>.json`, the defaults are used, and a warning appears at the top of the page.

### Update

```bash
git pull
```

Then start the app as usual. The start script installs any new requirements by itself, and your `data/` folder is untouched.

### If something goes wrong

| What you see | What to do |
|---|---|
| "Python 3.11 or newer is needed" | Install it from python.org. On Windows, tick "Add python.exe to PATH" |
| "only one usage of each socket address" (Windows) or "address already in use" | Another copy of the app, or another program, is using port 8000. Close it, or set `PORT` to another number |
| A source shows "skipped" in the fetch log | That site blocked or timed out (LinkedIn often answers 429). The rest still come through, so try again later |
| "Can't reach the local server" | The start window was closed. Start the app again |
| The extension says "Can't reach the job hunt app" | The app isn't running, or it's on a port other than 8000 |

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q                               # 131 unit and API tests, about 15 s, no network
python -m playwright install chromium
python -m pytest -q -m e2e                        # 13 tests in a real browser
python -m pytest -q -m live                       # 9 checks against the real job sites (needs internet)
```

| Layer | What is checked |
|---|---|
| **Unit** | Filters, experience parsing and every part of the score. Every source's parser runs against saved sample responses shaped like the real APIs, including pandas NaN values from the scrapers |
| **API** | Every endpoint, on a temporary database |
| **Security** | The host check, cross-site write refusal and CSV formula escaping |
| **Daily use** | Damaged or hand-edited settings files, wrong value types, restarts keeping data, non-English text, backups (consistent copy, newest 7 kept), and a stress test: a 3,000-job fetch writing while 600 applications are saved, with no lock errors and nothing lost |
| **Browser (e2e)** | A real server and Chromium: ranking order, shortlist/applied/skip, apply kit, moving cards and CSV download, adding an application, profile save and the demo banner, the Fetch button, a phone-width screen, the server going away, and zero JavaScript errors throughout |
| **Extension (e2e)** | The extension's fill code on a sample application form: labels, placeholders, autocomplete hints, a select, a React-style input; never overwrites, never touches passwords, never submits, reports what it couldn't fill |
| **Live** | The real careers feeds, remote boards, Hacker News and Indeed still answer in the shape the parsers expect |

**CI** runs on every push: the unit tests on Python 3.11, 3.12 and 3.13 on Ubuntu and Windows, plus the browser tests. **Every Monday** it also runs the live checks, so a job site that changes its API shows up as a failed run, not as jobs quietly going missing.

## Project layout

```
src/jobhunt/
  app.py            FastAPI app: API, security middleware, background fetch
  filters.py        what counts as senior, non-tech, fresher, in India; years of experience asked for
  jobs.py           raw listing -> one job record
  sources/boards.py JobSpy and python-job-scraper
  sources/feeds.py  Greenhouse, Lever, Ashby, remote boards, Hacker News
  matcher.py        score, breakdown, gaps, best projects, apply kit
  store.py          SQLite (JSON documents in 3 tables)
  tailor.py         optional Claude cover notes
  demo_profile.py   made-up profile used until you save yours
  static/index.html the whole UI (no build step)
start.bat, start.sh one-step setup and start (picks Python 3.11+, installs, opens the page)
extension/          Chrome / Edge autofill extension
scripts/            evaluate.py, sample_jobs.py, make_demo_data.py, screenshots.py
eval/               labels, rubric and results
tests/              pytest: unit and API; e2e/ (browser), live/ (real sites)
```

## Limits

- **Title-only listings.** 613 of the 1,050 jobs collected (58%, mostly LinkedIn through JobSpy) came without a description, so only the title can be matched. Ranking is weaker on them (AUC 0.68 against 0.75 with a description).
- **Scraping is fragile.** Board sites block or change their pages, and LinkedIn rate-limits heavily. Searches that fail are skipped, not retried. The careers feeds and remote boards are official public JSON and much steadier.
- **Seniority in the description is missed.** It's only read from the title, so a "Python Developer" posting that says "Senior" in its first line still scores high.
- **The score is keyword-based.** It doesn't understand that "Django REST" implies Python unless an alias says so. Aliases in the profile are the fix, not a model.
- **For personal use.** It runs locally for one person, at a polite rate, on public listings. It isn't built or meant for bulk collection, so respect each site's terms.
