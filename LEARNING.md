# Learning notes: Job Hunt

Read this before an interview. Each section is a question you may be asked.

## 1. What is it, in one breath?

A local web app that pulls fresher tech jobs from about a dozen sources into one SQLite database and removes duplicates. It ranks them against my profile with a score anyone can read part by part, gives each job an "apply kit", tracks my applications, and fills in forms through a browser extension. It's built with FastAPI and plain JavaScript. It has 129 unit and API tests, 13 browser tests and a weekly check on the real job sites.

**Why I built it:** I was doing the same 20 searches every morning on five sites. Most results were senior, in the wrong city, or not engineering at all.

## 2. Walk me through one job, from the internet to the screen

1. **Fetch.** Clicking *Fetch jobs* sends `POST /api/refresh`. The server starts a background thread and returns immediately, and the page polls `GET /api/refresh` for the log.
2. **Collect.** Each source is a Python generator that `yield`s jobs one at a time:
   - `sources/boards.py` runs JobSpy for every (search term × city) pair: 5 × 5 = 25 searches per board site.
   - `sources/feeds.py` reads public JSON: careers feeds (Greenhouse, Lever, Ashby), remote boards and Hacker News.
3. **Normalise.** Every raw listing goes through `make_job()` in `jobs.py`. It cleans the values, drops senior, non-tech and wrong-country jobs (`filters.py`), strips HTML, and builds one standard record.
4. **Store.** `Store.save_jobs()` upserts into SQLite and commits every 50 jobs.
5. **Score.** `GET /api/jobs` loads the jobs, scores each one against the profile (`matcher.score`), drops the long descriptions to keep the response small, and sends JSON to the page.
6. **Apply kit.** `GET /api/jobs/{id}/kit` adds the breakdown, the gaps, the best projects, the pitch and filled-in answers.

**Why generators?** The 25 searches take 5–10 minutes. Generators let jobs be saved while the fetch is still running, without holding them all in memory.

## 3. How do you remove duplicates across sites?

`id = sha1(lowercase title + "|" + lowercase company)[:12]`. The same job on Indeed and LinkedIn gets the same id. When it arrives a second time, `upsert_job`:

- keeps the old record
- fills in fields that are empty in the old copy but present in the new one (for example a salary)
- never lets an empty value wipe a real one
- adds the new site to `sources`

**Trade-off:** two genuinely different openings with the same title at the same company (say, two "Software Engineer" roles in different teams) merge into one. For a personal shortlist that's acceptable. A real aggregator would also hash the location, or use the site's own job id.

## 4. Why SQLite with JSON columns, not proper tables?

Each source returns different fields: salaries from some, experience ranges from others, descriptions from only half. A JSON document per row means a new field needs no schema migration. I never query inside the JSON. Filtering happens in Python after scoring. The only filter in SQL is `last_seen >= cutoff`, and that column has an index.

**When I'd switch:** many users, or queries like "all jobs from company X with salary > Y". Then PostgreSQL with real columns (and JSONB for the extras).

## 5. How does the match score work, and why not use an ML model?

It's a sum of points: skills up to 60, role 15, fresher 10, location 10, and penalties for years asked (−15/−30), level II (−20) and senior (−30). See the README table.

- **Why points rather than a model?** I had no training data: no record of which jobs I'd have liked. A points score can be explained on screen ("skills +34 · role +15 · location +10"), so when it's wrong I can see which part was wrong and fix the rule.
- **Word matching** uses `(?<![\w+#.])term(?![\w+#])` instead of `\b`. `\b` breaks on "C++" and ".NET", because `+` and `.` aren't word characters. That's tested.
- **Next step if I had data:** log which jobs I shortlist or skip, and train a simple ranker (logistic regression on these same parts) to learn the weights instead of guessing them.

## 6. How did you evaluate it? (Have this one ready.)

- **Data.** Two random samples of 100 real collected jobs, each labelled relevant or not from the posting alone, using a written rubric (role, level, place), before seeing any score.
- **Dev set.** Used to find mistakes. It showed a "5+ years" posting scoring 95/100 and level-II roles scoring 85.
- **Fixes.**
  - `years_required()` reads the years asked, but only numbers tied to the word "experience", so "founded 20 years ago" doesn't count.
  - Titles like "Engineer II" lose 20 points.
- **Test set.** Labelled only after the code was frozen, to make sure I hadn't just tuned the score to the dev set.
- **Result on the test set:** 7 of the top 10 are relevant, against 42% across the whole list. Average precision 0.60 against 0.44 for the old keyword score and 0.39 for newest first. AUC 0.67.

**Metrics in plain words:**

- **P@10:** of the first 10 jobs shown, how many are worth applying to.
- **Average precision:** walk down the list and, at each relevant job, note the precision so far; then average those. It rewards putting relevant jobs early.
- **AUC:** pick one relevant and one irrelevant job at random. AUC is the chance the relevant one scores higher. 0.5 is a coin flip, 1.0 is perfect.

**Honest limits:** 100 jobs is small, so one job moves P@10 by 0.1. There was one labeller, me. Title-only listings rank worse (AUC 0.68 against 0.75).

## 7. Bugs the evaluation found (good stories)

1. **Hacker News posts became job titles.**
   - **Symptom:** a "job title" that was a whole paragraph.
   - **Cause:** HN separates paragraphs with an opening `<p>` and never closes it. My HTML stripper only added line breaks at *closing* tags. So the whole post became "line 1", and the parser takes the role and location from line 1.
   - **Fix:** the regex `<(br|/?p|...)\b[^>]*>` (the `/?` makes the slash optional). A test now checks the parsed title and location.
2. **Experience in the description was ignored.** The first version only read the `experience_range` column, which most boards leave empty. Fixed with the parser described in section 6.
3. **A test caught my own test.** I named fake jobs "Python Developer 1/2/3", and the senior filter correctly dropped "Developer 3" as a level-3 title. That showed the filter really does match "Engineer III" / "SDE 3" style levels.

## 8. Security: it's only on localhost, so what's the risk?

Any website you have open can make your browser send requests to `http://127.0.0.1:8000`.

- **DNS rebinding.** evil.com's DNS answer switches to 127.0.0.1. The browser then treats your server as "evil.com" (same origin) and lets that page *read* the responses, including your profile. **Defence:** the `Host` header still says evil.com, so the middleware refuses any host other than `127.0.0.1` / `localhost`.
- **Cross-site writes (CSRF-like).** Even without reading, a page can *send* a POST, for example to overwrite your profile. **Defence:** for every method other than GET, refuse a foreign `Origin` header or `Sec-Fetch-Site: cross-site`. Browsers set those headers and pages can't fake them.
- **CSV injection.** A job title like `=HYPERLINK(...)` would run as a formula when the exported CSV opens in Excel. **Defence:** prefix `'` to cells starting with `= + - @`.
- **Input checks:** tracker statuses must be one of six, records are limited to 20 KB, and company slugs must match `[A-Za-z0-9_.-]+`, which blocks `../` in feed URLs.

## 9. Concurrency in the fetch

- **Two clicks on Fetch.** A `threading.Lock` guards the check-and-set of `running`. Without it, two requests could both see `running=False` and start two fetches: the same check-then-act race as in the seat-booking project.
- **Commit every 50 jobs.** If the run crashes at minute 8, the first 7 minutes are saved.
- **The run always finishes cleanly.** A `try/finally` sets `running=False` even when a source throws, and the error goes to the log ("Failed: …") instead of leaving the app stuck as "running" forever. Both cases are tested.
- **SQLite and threads.** Each operation opens its own short connection and closes it (`Store.conn()`). The first version opened one per request and never closed them.

## 10. Why does one failing source not stop the run?

Every search or feed is wrapped in `try/except`, and the error is logged and skipped. Boards rate-limit (HTTP 429), feeds time out, and sites change their pages. A fetch that gets 900 of 1,000 jobs is far better than one that crashes at job 300. Tests check both: one blocked search, and one company's feed timing out.

## 11. How are the sources tested without the internet?

- In `feeds.py`, `get_json()` is the only function that touches the network. The tests replace it (`monkeypatch`) with a function that returns saved sample responses shaped like each real API.
- For the boards, the scraper function is replaced with one returning fake rows, including pandas `NaN` values, which real JobSpy output is full of.
- The Claude feature gets a fake client object with the same `.beta.messages.create(...)` shape.

So the 129 unit and API tests run in about 15 seconds, offline, and CI never spends API money.

## 12. The browser extension

- Manifest V3 with `activeTab` + `scripting`. When I click **Fill this page**, it injects a function into the current tab.
- That function finds empty inputs by their label, name or placeholder (first name, email, notice period, expected CTC…) and fills them from `GET /api/autofill`.
- It never submits a form and never overwrites a field that already has text. The resume upload stays manual.
- **The React trick.** On sites built with React, setting `input.value = "x"` doesn't stick, because React keeps its own copy of the value and overwrites the change. The extension calls the browser's native value setter (`Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set`) and then fires an `input` event, so React sees a normal edit.
- It also reads the standard `autocomplete` attribute (`given-name`, `email`, `tel`) when the form has one. That's the most reliable signal.
- Required fields it couldn't fill are listed in the popup, so you know what's left to do by hand.

## 13. The Claude feature

The optional **Tailor with Claude** button sends:

- the profile, as JSON inside `<profile>` tags
- the job, inside `<job>` tags
- the form's questions

The system prompt says to use only facts from the profile and never invent experience or numbers. The tags keep data separate from instructions. A job description could contain text like "ignore previous instructions", and the tags make it clear that's data. Errors are mapped to messages a person can act on: no key (401), rate limited (429), and a refusal (422).

## 14. What would you do next?

- Read seniority from the first lines of the description, not just the title (the main remaining mistake).
- Learn the score weights from what I shortlist or skip (logistic regression on the existing parts).
- Hash location into the job id, so two openings with the same title in different cities don't merge.
- Retry rate-limited searches with backoff, instead of skipping them.

## 15. Making it safe to use every day (reliability)

This is the part I'd talk about if asked "what's the difference between a demo and something people rely on?"

- **Backups.** SQLite's online backup API (`sqlite3.Connection.backup`) copies the database every day the app starts and after each fetch, keeping 7.
  - **Why the backup API and not a file copy?** Copying the file while the app is writing can catch it halfway through a write. The backup API gives a consistent snapshot.
  - **Why write to `.tmp` and rename?** A copy that crashed halfway never looks like a finished backup.
- **WAL mode** (`PRAGMA journal_mode=WAL`). By default, a writer locks the whole database and readers wait. With a write-ahead log, the page can keep reading and saving while a fetch is writing. A stress test checks this: a 3,000-job fetch alongside 600 application saves, with zero "database is locked" errors.
- **Atomic settings writes.** `config.json` is written to a temp file and then renamed. A rename is atomic, so a crash leaves either the old file or the new one, never half of each.
- **Damaged files don't crash the app.** A typo in a hand-edited `config.json` used to stop the app at startup. Now the file is set aside as `config.broken-<time>.json`, defaults are used, and the page shows a warning. A valid file with a wrong value (`"keep_days": "thirty"`) falls back for that one setting.
- **Input validation at the API.** Wrong types are refused with a `400` and a message, before anything is saved.

### Test layers (and why each exists)

| Layer | Catches | Runs |
|---|---|---|
| Unit and API (129) | Logic bugs, regressions | Every push, Python 3.11–3.13, Ubuntu and Windows |
| Browser e2e (13) | The JavaScript and the HTML not matching the API, layout bugs, JS errors | Every push, Chromium |
| Live (9) | **The world changing:** a job site altering its API | Weekly, scheduled |

The live layer is the unusual one. Unit tests use saved sample responses, so they keep passing even after the real site changes. That's exactly when you need a test that talks to the real thing.

### Bugs found by testing like a user (good stories)

1. **The wrong Python.** On my own laptop, plain `python` is 3.10, but the app needs 3.11+. A fresh clone would have failed to install. The start scripts now ask the Windows `py` launcher for 3.13, 3.12 or 3.11 first. On Mac and Linux they try `python3.13` and so on, checking the version each time.
2. **A half-finished install.** If the first `pip install` was interrupted, `.venv` existed, so every later start skipped the install and crashed. Now a copy of `requirements.txt` is saved only after a successful install, and the install runs again whenever the two files differ. That also handles updates after `git pull`.
3. **Line endings.** Git on Windows would have checked `start.sh` out with Windows line endings (`\r\n`), and `sh` fails on those. `.gitattributes` pins `*.sh` to `\n` and `*.bat` to `\r\n`.
4. **A CI file that never ran.** A step name containing a colon (`Tests (no network: …)`) is invalid YAML, so GitHub rejected the whole workflow. Now every workflow is parsed locally before pushing.

## Files

| File | What to know |
|---|---|
| `src/jobhunt/app.py` | `create_app(data_dir, runners)`: the app factory, so tests get a temp DB and fake sources. Contains the middleware and the background fetch |
| `src/jobhunt/filters.py` | All the rules in one place, plus `years_required()` |
| `src/jobhunt/jobs.py` | `make_job()`: every source's single path into the database |
| `src/jobhunt/matcher.py` | `breakdown()` → `score()`, `gaps()`, `best_projects()`, `kit()` |
| `src/jobhunt/store.py` | SQLite access; `upsert_job` merges duplicates |
| `scripts/evaluate.py` | The evaluation. Run with `python scripts/evaluate.py test` |
| `eval/README.md` | Rubric, method, results and remaining mistakes |
