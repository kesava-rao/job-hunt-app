"""Turn a raw listing from any source into one job record, or None if it should be dropped."""
import html
import math
import re
from datetime import date, datetime

from .filters import area_of, experience_ok, india_ok, job_id, title_ok

DESC_LIMIT = 6000


def clean(v):
    """Scraper output mixes None, NaN, pandas NaT, dates and padded strings. Return a plain string or None."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if type(v).__name__ in ("NaTType", "NAType"):
        return None
    s = str(v).strip()
    return None if s.lower() in ("", "nan", "nat", "none") else s


def strip_html(s):
    s = html.unescape(s or "")
    # Opening <p> too: Hacker News starts each paragraph with <p> and never closes it.
    s = re.sub(r"<(br|/?p|/?li|/?div|/?h\d)\b[^>]*>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"[ \t\r\f\v]+", " ", html.unescape(s)).strip()


def snippet(desc):
    return re.sub(r"\s+", " ", re.sub(r"[#*_>`\[\]\\]", " ", desc or "")).strip()[:280]


def make_job(*, title, company, location, remote, url, posted, description, site, source,
             experience=None, salary=None, require_tech=False, area=None):
    """Apply the fresher/India rules and build the record. `salary` is (min, max, interval, currency)."""
    title, company, location, url = clean(title), clean(company), clean(location) or "", clean(url)
    if not title or not url or not url.startswith("https://"):
        return None
    if not title_ok(title, require_tech) or not experience_ok(clean(experience)):
        return None
    remote = bool(remote) or "remote" in location.lower()
    if area != "Remote" and not india_ok(location or area or "", remote):
        return None
    desc = strip_html(clean(description) or "")[:DESC_LIMIT]
    smin, smax, interval, currency = salary or (None, None, None, None)
    return {
        "id": job_id(title, company),
        "title": title,
        "company": company or "Unknown",
        "location": location or ("Remote" if remote else (area or "")),
        "area": area or area_of(location, remote),
        "remote": remote,
        "site": clean(site),
        "source": source,
        "url": url,
        "posted": (clean(posted) or "")[:10] or None,
        "salary_min": clean(smin),
        "salary_max": clean(smax),
        "salary_interval": clean(interval),
        "currency": clean(currency),
        "experience": clean(experience),
        "description": desc,
        "snippet": snippet(desc),
    }
