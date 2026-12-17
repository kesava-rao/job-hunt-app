"""Score a job against the profile (0-100) and build its apply kit.

The score is a transparent sum of points, so every number on screen can be explained:
  skills   up to 60  each profile skill found in the title (x2) or description (x1), weighted by level
  role     +15       title contains a preferred-role word (python, backend, ai, ml, llm, ...)
  fresher  +10       title or first part of the description says fresher / junior / new grad, or asks for 0-1 years
  location +10       job is in a preferred city, or remote and the profile accepts remote
  experience -15/-30 the posting asks for 2 / 3+ years of experience
  level    -20       title is a level-II role ("Engineer II", "SDE-2")
  senior   -30       title is above entry level (most are filtered out before this)
"""
import re
from functools import lru_cache

from .filters import FRESHER, MID_LEVEL, SENIOR, years_required

LEVEL_WEIGHT = {"strong": 3, "working": 2, "familiar": 1}
SKILL_POINTS_FOR_FULL = 14   # e.g. 3 strong skills in the title + a few in the text = full 60
ROLE_WORDS = {"python", "backend", "ai", "ml", "llm"}

# Common tech terms a job may ask for; shown as "gaps" when the profile doesn't list them.
VOCAB = ["java", "spring", "spring boot", "golang", "rust", "scala", "kotlin", "c++", "c#", ".net", "typescript",
         "javascript", "react", "angular", "vue", "node.js", "django", "flask", "fastapi", "graphql", "grpc",
         "postgresql", "mysql", "mongodb", "redis", "elasticsearch", "kafka", "rabbitmq", "spark", "airflow",
         "snowflake", "dbt", "kubernetes", "docker", "terraform", "aws", "gcp", "azure", "linux", "ci/cd",
         "microservices", "system design", "pytorch", "tensorflow", "llm", "rag", "langchain", "llamaindex",
         "computer vision", "nlp", "mlops", "pandas", "tableau", "power bi", "selenium", "android", "ios"]


def _rx(term):
    # Word boundaries that also work for terms like "c++", "c#" and ".net" (\b alone fails on those).
    return rf"(?<![\w+#.]){re.escape(term.lower())}(?![\w+#])"


@lru_cache(maxsize=1024)
def _compiled(terms):
    return re.compile("|".join(_rx(t) for t in terms), re.I) if terms else None


def skill_terms(skill):
    return tuple(sorted({skill["name"].lower(), *[a.lower() for a in skill.get("aliases", []) if a.strip()]}))


def _text(job):
    return (job.get("description") or job.get("snippet") or "").lower()


def breakdown(job, profile):
    """Points per part of the score, plus the skills that matched."""
    title, text = (job.get("title") or "").lower(), _text(job)
    matched, pts = [], 0
    for s in profile.get("skills", []):
        rx = _compiled(skill_terms(s))
        if not rx:
            continue
        w = LEVEL_WEIGHT.get(s.get("level"), 1)
        if rx.search(title):
            pts += w * 2  # a skill in the title is the job's main ask
        elif rx.search(text):
            pts += w
        else:
            continue
        matched.append(s["name"])
    prefs = profile.get("preferences", {})
    role_words = {w for r in prefs.get("roles", []) for w in re.findall(r"[a-z]+", r.lower())} - {"engineer", "developer"}
    years = years_required(f"{title}\n{text}")
    parts = {
        "skills": 60 * min(1.0, pts / SKILL_POINTS_FOR_FULL),
        "role": 15 if any(re.search(rf"\b{re.escape(w)}\b", title) for w in role_words | ROLE_WORDS) else 0,
        "fresher": 10 if FRESHER.search(title) or FRESHER.search(text[:1500]) or (years is not None and years <= 1) else 0,
        "location": 10 if (job.get("area") or "") in prefs.get("cities", []) or (job.get("remote") and prefs.get("remote")) else 0,
        "experience": -30 if years is not None and years >= 3 else -15 if years is not None and years >= 2 else 0,
        "level": -20 if MID_LEVEL.search(title) else 0,
        "senior": -30 if SENIOR.search(title) else 0,
    }
    return parts, matched


def score(job, profile):
    parts, matched = breakdown(job, profile)
    return max(0, min(100, round(sum(parts.values())))), matched


def gaps(job, profile):
    text = f"{job.get('title') or ''} {_text(job)}".lower()
    have = [_compiled(skill_terms(s)) for s in profile.get("skills", [])]
    return [t for t in VOCAB if re.search(_rx(t), text) and not any(rx and rx.search(t) for rx in have)][:8]


def best_projects(job, profile, k=2):
    """Projects (and current job) whose stack/keywords appear in the posting, most hits first."""
    text = f"{job.get('title') or ''} {_text(job)}".lower()
    items = [{**p, "_kind": "project"} for p in profile.get("projects", [])] + \
            [{**e, "name": f"{e['title']} at {e['company']}", "_kind": "experience"} for e in profile.get("experience", [])]
    ranked = []
    for p in items:
        terms = dict.fromkeys(t.lower() for t in p.get("stack", []) + p.get("keywords", []) if t.strip())
        hits = [t for t in terms if re.search(_rx(t), text)]
        if hits:
            ranked.append((len(hits) + (1 if p["_kind"] == "experience" else 0), p, hits))
    ranked.sort(key=lambda r: -r[0])
    if not ranked:  # never return an empty kit
        ranked = [(0, p, []) for p in items[:k]]
    return [{"name": p["name"], "kind": p["_kind"], "why": hits[:5], "bullet": (p.get("bullets") or [""])[0]}
            for _, p, hits in ranked[:k]]


def _fill(template, ctx):
    return re.sub(r"\{(\w+)\}", lambda m: str(ctx.get(m.group(1), m.group(0))), template)


def kit(job, profile):
    match, matched = score(job, profile)
    projects = best_projects(job, profile)
    b, prefs = profile.get("basics", {}), profile.get("preferences", {})
    edu = (profile.get("education") or [{}])[0]
    role, company = job.get("title") or "this role", job.get("company") or "your team"
    top = ", ".join(matched[:5]) or "Python and backend development"
    ctx = {"company": company, "role": role, "top_skills": top,
           "project": projects[0]["name"] if projects else "my recent projects"}
    proj_lines = " ".join(f"{p['name']}: {p['bullet']}" for p in projects if p["bullet"])
    exp = (profile.get("experience") or [None])[0]
    exp_line = f" I currently work as {exp['title']} at {exp['company']}." if exp else ""
    focus = (b.get("headline") or "Backend and AI engineering").split(":")[-1].strip()
    notice = (prefs.get("notice_period") or "Immediate").strip()
    join = "immediately" if notice.lower().startswith("immediate") else f"with a notice period of {notice}"
    grad = " ".join(x for x in (edu.get("end"), edu.get("degree"), edu.get("field")) if x)
    pitch = (
        f"Hi {company} team,\n\n"
        f"I'm {b.get('full_name', '')}, a {grad} graduate focused on {focus} work. "
        f"I'd like to apply for the {role} role.{exp_line}\n\n"
        f"Most relevant to this role: {proj_lines}\n\n"
        f"I work with {top}, and I can join {join}. "
        f"GitHub: {b.get('github', '')} · LinkedIn: {b.get('linkedin', '')}\n\n"
        f"Thanks,\n{b.get('full_name', '')}\n{b.get('phone', '')} · {b.get('email', '')}"
    )
    answers = [{"q": _fill(a["q"], ctx), "a": _fill(a["a"], ctx)} for a in profile.get("answers", [])]
    return {"job": job, "match": match, "matched": matched, "gaps": gaps(job, profile),
            "projects": projects, "pitch": pitch, "answers": answers}
