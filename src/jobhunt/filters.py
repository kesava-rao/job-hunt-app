"""Rules that decide whether a listing is worth showing to a fresher looking for tech roles in India.

Every source (job boards, company careers feeds, remote boards, Hacker News) runs through these same rules,
so a listing is judged the same way wherever it came from.
"""
import hashlib
import re

# Titles above entry level. "Engineer III", "SDE 3" and "5+ years" count too.
SENIOR = re.compile(
    r"\b(senior|sr\.?|lead|principal|staff|manager|head|director|architect|vp|[4-9]\+?\s*(yrs|years)|10\+)\b"
    r"|\b(engineer|scientist|developer|sde|analyst)\s*(iii|iv|v|3|4|5)\b|\bsde[- ]?(iii|3)\b",
    re.I,
)
# Non-engineering roles that keyword searches drag in ("Python trainer", "AI sales").
OFF_TARGET = re.compile(r"\b(sales|marketing|hr|recruiter|teacher|tutor|trainer|faculty|accountant|bpo|voice)\b", re.I)
# A title must look like a tech role. Job boards already searched for tech terms, so this is only applied to
# careers feeds, which list every opening the company has (finance, legal, design...).
TECH = re.compile(
    r"\b(engineer|engineering|developer|software|backend|back-end|full[- ]?stack|python|sde|machine learning|ml|ai|"
    r"data scientist|data engineer|platform|devops|sre|applied scientist|research engineer|intern|graduate|new grad|"
    r"programmer)\b",
    re.I,
)
FRESHER = re.compile(
    r"\b(fresher|freshers|entry[- ]level|new grad|graduate|junior|jr\.?|associate|trainee|0\s*-\s*[12]\s*(yrs|years)|"
    r"intern(ship)?|campus|early career|sde[- ]?(i|1))\b",
    re.I,
)
# "Engineer II", "SDE-2", "Level 2": usually 2-4 years in India. Not dropped (some take strong freshers), but ranked lower.
MID_LEVEL = re.compile(r"\b(engineer|developer|sde|scientist|analyst)\s*[- ]?\s*(ii|2)\b|\bsde\s*[- ]?\s*(ii|2)\b|\blevel\s*2\b", re.I)
_NUM = r"(\d{1,2}(?:\.\d)?)"
_RANGE = rf"{_NUM}\s*(?:\+|plus)?\s*(?:(?:-|–|—|to)\s*\d{{1,2}}(?:\.\d)?)?\s*\+?\s*(?:years?|yrs?|yoe)\b"
# Years of experience asked for. Only numbers tied to the word "experience" count, so "founded 20 years ago" doesn't.
EXPERIENCE = [
    re.compile(rf"(?:experience|exp)\b[^.\n\d]{{0,25}}{_RANGE}", re.I),        # "Experience: 3-5 years"
    re.compile(rf"{_RANGE}[^.\n\d]{{0,30}}experience", re.I),                  # "5+ years of hands-on experience"
    re.compile(rf"(?:minimum|min\.?|at least)\s*(?:of\s*)?{_RANGE}", re.I),    # "minimum 3 years"
    re.compile(rf"{_NUM}\s*(?:\+|(?:-|–|to)\s*\d{{1,2}})?\)?\s*yoe\b", re.I),        # "(5-7) YOE"
    re.compile(rf"years\s+of\s+experience[^\d\n]{{0,10}}{_NUM}", re.I),           # "Years of Experience 5-8"
]
INDIA = re.compile(r"india|bengaluru|bangalore|hyderabad|gurgaon|gurugram|noida|delhi|pune|chennai|mumbai|kolkata|ahmedabad", re.I)
OPEN_REMOTE = re.compile(r"worldwide|anywhere|global|apac|asia|international|any location|all countries", re.I)

AREAS = (("hyderabad", "Hyderabad"), ("bengaluru", "Bengaluru"), ("bangalore", "Bengaluru"), ("gurgaon", "Gurugram"),
         ("gurugram", "Gurugram"), ("noida", "Noida"), ("delhi", "Delhi NCR"), ("pune", "Pune"), ("chennai", "Chennai"),
         ("mumbai", "Mumbai"))


def job_id(title, company):
    """Same title at the same company = same job, whichever site it was found on."""
    key = f"{(title or '').strip().lower()}|{(company or '').strip().lower()}"
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def title_ok(title, require_tech=False):
    if not title or SENIOR.search(title) or OFF_TARGET.search(title):
        return False
    return not require_tech or bool(TECH.search(title))


def experience_ok(text):
    """'0-2 years' or '1 yr' is fine; '3-5 years' is not. No stated range counts as fine."""
    if not text:
        return True
    m = re.match(r"\s*(\d+)", str(text))
    return not m or int(m.group(1)) <= 1


def years_required(text, window=3000):
    """Smallest 'years of experience' the posting asks for, or None if it doesn't say."""
    found = [float(m.group(1)) for rx in EXPERIENCE for m in rx.finditer((text or "")[:window])]
    return min(found) if found else None


def india_ok(location, remote):
    """In India, or remote and open to India (worldwide, APAC...). A remote role with no location given is kept."""
    loc = location or ""
    if INDIA.search(loc):
        return True
    return bool(remote) and (not loc.strip() or bool(OPEN_REMOTE.search(loc)))


def area_of(location, remote):
    low = (location or "").lower()
    for needle, area in AREAS:
        if needle in low:
            return area
    if remote:
        return "Remote"
    return "India" if "india" in low else ""
