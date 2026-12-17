"""Job boards (Indeed, LinkedIn, Naukri, Glassdoor) through two open-source scrapers: JobSpy and python-job-scraper.

Both return a pandas DataFrame with the same column names, so one normaliser handles both.
"""
import importlib.util
import time

from ..jobs import make_job

LABELS = {"jobspy": "JobSpy", "jobscraper": "python-job-scraper"}


def _jobspy(sites, term, location, remote, hours, n):
    from jobspy import scrape_jobs
    return scrape_jobs(site_name=sites, search_term=term, location=location, is_remote=remote,
                       results_wanted=n, hours_old=hours, country_indeed="India", verbose=0)


def _jobscraper(sites, term, location, remote, hours, n):
    from jobscraper import scrape_jobs
    return scrape_jobs(site_name=sites, search_term=term, location=location, is_remote=remote,
                       results_wanted=n, hours_old=hours, country_indeed="india", verbose=0)


RUNNERS = {"jobspy": _jobspy, "jobscraper": _jobscraper}
MODULES = {"jobspy": "jobspy", "jobscraper": "jobscraper"}


def available(src):
    """True when the scraper's package is installed. python-job-scraper is only published for Python 3.13+."""
    return importlib.util.find_spec(MODULES[src]) is not None


def normalise(row, source_label, area):
    """One scraper row -> job record (or None). `area` is the city or 'Remote' this search was for."""
    salary = (row.get("min_amount"), row.get("max_amount"), row.get("interval"), row.get("currency"))
    return make_job(
        title=row.get("title"), company=row.get("company"), location=row.get("location"),
        remote=area == "Remote" or str(row.get("is_remote")).lower() == "true",
        url=row.get("job_url_direct") if str(row.get("job_url_direct") or "").startswith("https://") else row.get("job_url"),
        posted=row.get("date_posted"), description=row.get("description"), site=row.get("site"),
        source=source_label, experience=row.get("experience_range"), salary=salary, area=area,
    )


def run(config, sources, hours, log, pause=2.0):
    """Yield job records for every (search term x location) pair. One failing search never stops the run."""
    combos = [(t, loc) for t in config["search_terms"] for loc in config["locations"]]
    if config.get("include_remote", True):
        combos += [(t, "Remote") for t in config["search_terms"]]
    per = int(config.get("results_per_search", 15))
    found = 0
    for src in sources:
        sites = config["sites"].get(src) or []
        if not sites:
            continue
        if not available(src):
            log(f"{LABELS[src]}: not installed on this Python, skipped.")
            continue
        log(f"{LABELS[src]}: {', '.join(sites)}")
        for i, (term, area) in enumerate(combos, 1):
            log(f"  [{i}/{len(combos)}] {term} · {area}")
            try:
                df = RUNNERS[src](sites, term, "India" if area == "Remote" else area, area == "Remote", hours, per)
            except Exception as e:  # sites block or change their pages; skip this search and carry on
                log(f"    skipped: {str(e)[:120]}")
                continue
            for row in df.to_dict("records"):
                job = normalise(row, LABELS[src], area)
                if job:
                    found += 1
                    yield job
            time.sleep(pause)  # be polite to the boards
    log(f"Job boards done. {found} matching listings found.")
