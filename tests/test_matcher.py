from jobhunt import matcher
from jobhunt.demo_profile import DEMO_PROFILE

PROFILE = {
    "skills": [{"name": "Python", "level": "strong"}, {"name": "FastAPI", "level": "strong"},
               {"name": "C++", "level": "working"}, {"name": "LLMs", "level": "strong", "aliases": ["llm", "genai"]}],
    "preferences": {"roles": ["Backend Engineer"], "cities": ["Hyderabad"], "remote": True},
    "projects": [{"name": "Booking API", "stack": ["FastAPI", "PostgreSQL"], "keywords": ["concurrency"],
                  "bullets": ["Never double-sells."]},
                 {"name": "Invoice AI", "stack": ["Claude API"], "keywords": ["llm", "ocr"], "bullets": ["Reads invoices."]}],
    "experience": [],
    "basics": {"full_name": "Test Person", "headline": "Engineer: Backend"},
    "education": [{"end": "2026", "degree": "B.Tech", "field": "CSE"}],
    "answers": [{"q": "Why {company}?", "a": "Because of {top_skills} and {project}."}],
}


def job(**kw):
    return {"title": "Software Engineer", "description": "", "area": "", "remote": False, **kw}


def test_breakdown_parts():
    parts, matched = matcher.breakdown(job(title="Python Backend Engineer (Fresher)", description="FastAPI", area="Hyderabad"),
                                       PROFILE)
    # Python in title: 3*2, FastAPI in text: 3 -> 9 of 14 points -> 60 * 9/14
    assert round(parts["skills"], 2) == round(60 * 9 / 14, 2)
    assert parts["role"] == 15 and parts["fresher"] == 10 and parts["location"] == 10
    assert parts["experience"] == parts["level"] == parts["senior"] == 0
    assert matched == ["Python", "FastAPI"]


def test_score_clamped_and_skill_cap():
    rich = job(title="Python FastAPI LLM Engineer, junior", description="c++", area="Hyderabad")
    assert matcher.score(rich, PROFILE)[0] == 95          # 60 + 15 + 10 + 10, capped skills
    assert matcher.score(job(title="Senior Accountant"), PROFILE)[0] == 0


def test_symbols_in_skill_names_match_as_words():
    assert matcher.score(job(description="We use C++ daily"), PROFILE)[1] == ["C++"]
    assert matcher.score(job(description="We use C daily"), PROFILE)[1] == []
    assert matcher.score(job(description="snake_python_case"), PROFILE)[1] == []


def test_alias_counts_as_the_skill():
    assert matcher.score(job(description="GenAI products"), PROFILE)[1] == ["LLMs"]


def test_remote_counts_as_location_only_if_wanted():
    remote = job(remote=True)
    assert matcher.breakdown(remote, PROFILE)[0]["location"] == 10
    no_remote = {**PROFILE, "preferences": {**PROFILE["preferences"], "remote": False}}
    assert matcher.breakdown(remote, no_remote)[0]["location"] == 0


def test_title_only_jobs_still_score():
    # Many board listings arrive without a description; the title alone must still rank them.
    assert matcher.score(job(title="Python Developer"), PROFILE)[0] > matcher.score(job(title="Java Developer"), PROFILE)[0]


def test_gaps_lists_missing_skills_only():
    gaps = matcher.gaps(job(description="Python, Kubernetes, Kafka and FastAPI"), PROFILE)
    assert gaps == ["kafka", "kubernetes"]


def test_best_projects_ranked_by_hits_with_fallback():
    best = matcher.best_projects(job(description="LLM and OCR work"), PROFILE)
    assert best[0]["name"] == "Invoice AI" and best[0]["why"] == ["llm", "ocr"]
    fallback = matcher.best_projects(job(description="nothing related"), PROFILE)
    assert [p["name"] for p in fallback] == ["Booking API", "Invoice AI"]


def test_kit_fills_templates():
    k = matcher.kit(job(title="Backend Engineer", company="Acme", description="python and fastapi"), PROFILE)
    assert k["answers"][0] == {"q": "Why Acme?", "a": "Because of Python, FastAPI and Booking API."}
    assert "Hi Acme team" in k["pitch"] and "2026 B.Tech CSE graduate" in k["pitch"] and "join immediately" in k["pitch"]


def test_demo_profile_works_end_to_end():
    k = matcher.kit(job(title="Python Developer", company="Acme", description="FastAPI, PostgreSQL, Redis"), DEMO_PROFILE)
    assert k["match"] > 40 and "Ticket Booking API" in k["pitch"]


def test_years_asked_for_lowers_the_score():
    base = job(title="Python Developer", area="Hyderabad")
    def pts(desc):
        return matcher.breakdown({**base, "description": desc}, PROFILE)[0]
    assert pts("Experience: 5+ years in Python")["experience"] == -30
    assert pts("2-4 years of relevant experience")["experience"] == -15
    p = pts("Experience: 0-1 year")
    assert p["experience"] == 0 and p["fresher"] == 10
    assert pts("We were founded 20 years ago")["experience"] == 0


def test_level_two_titles_rank_lower():
    assert matcher.breakdown(job(title="ML Engineer II"), PROFILE)[0]["level"] == -20
    assert matcher.breakdown(job(title="SDE-2, Backend"), PROFILE)[0]["level"] == -20
    assert matcher.breakdown(job(title="SDE 1"), PROFILE)[0]["level"] == 0
