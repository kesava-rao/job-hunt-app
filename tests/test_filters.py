import math

import pytest

from jobhunt.filters import MID_LEVEL, area_of, experience_ok, india_ok, job_id, title_ok, years_required
from jobhunt.jobs import clean, make_job


@pytest.mark.parametrize("title", [
    "Senior Backend Engineer", "Sr. Python Developer", "Tech Lead - Platform", "Engineering Manager",
    "Software Engineer III", "SDE 3", "Data Scientist IV", "Python Developer (5+ years)", "Principal ML Engineer",
])
def test_senior_titles_dropped(title):
    assert not title_ok(title)


@pytest.mark.parametrize("title", ["Python Trainer", "AI Sales Executive", "HR Recruiter - Tech", "Faculty, Computer Science"])
def test_off_target_titles_dropped(title):
    assert not title_ok(title)


@pytest.mark.parametrize("title", ["Backend Engineer", "SDE 1", "Software Engineer I", "Junior Python Developer",
                                   "Associate ML Engineer", "Graduate Engineer Trainee"])
def test_entry_titles_kept(title):
    assert title_ok(title)


def test_careers_feeds_need_a_tech_title():
    assert not title_ok("Legal Counsel", require_tech=True)
    assert not title_ok("Brand Designer", require_tech=True)
    assert title_ok("Software Engineer, Payments", require_tech=True)
    assert title_ok("Legal Counsel")            # boards already searched for tech terms, so no check there


@pytest.mark.parametrize("text,ok", [(None, True), ("", True), ("0-2 years", True), ("1 yr", True),
                                     ("2-5 years", False), ("3+ years", False), ("Fresher", True)])
def test_experience(text, ok):
    assert experience_ok(text) is ok


def test_india_rules():
    assert india_ok("Bengaluru, Karnataka", False)
    assert india_ok("Remote - India", True)
    assert india_ok("Remote (Worldwide)", True)
    assert india_ok("", True)                        # remote with no restriction stated
    assert not india_ok("Remote - US only", True)
    assert not india_ok("San Francisco, CA", False)
    assert not india_ok("", False)


def test_area():
    assert area_of("Bangalore, KA", False) == "Bengaluru"
    assert area_of("Gurgaon, Haryana", False) == "Gurugram"
    assert area_of("Anywhere", True) == "Remote"
    assert area_of("India", False) == "India"


def test_job_id_ignores_case_and_spaces():
    assert job_id("Backend Engineer", "Acme") == job_id(" backend engineer ", "ACME ")
    assert job_id("Backend Engineer", "Acme") != job_id("Backend Engineer", "Other")


def test_clean_handles_scraper_values():
    assert clean(float("nan")) is None
    assert clean("  nan ") is None
    assert clean("  x ") == "x"
    assert clean(None) is None
    assert not math.isnan(float(clean(5.0)))


BASE = dict(title="Backend Engineer", company="Acme", location="Hyderabad, India", remote=False,
            url="https://acme.example/jobs/1", posted="2026-12-10T08:00:00Z", description="<p>Python &amp; <b>SQL</b></p>",
            site="Acme careers", source="Company boards")


def test_make_job_builds_record():
    j = make_job(**BASE)
    assert j["id"] == job_id("Backend Engineer", "Acme")
    assert j["area"] == "Hyderabad"
    assert j["posted"] == "2026-12-10"
    assert j["description"] == "Python & SQL"
    assert j["snippet"] == "Python & SQL"


@pytest.mark.parametrize("change", [
    {"url": "http://acme.example/jobs/1"},          # not https
    {"url": None},
    {"title": "Senior Backend Engineer"},
    {"location": "Berlin, Germany"},
    {"experience": "3-5 years"},
])
def test_make_job_drops(change):
    assert make_job(**{**BASE, **change}) is None


def test_remote_search_area_skips_location_check():
    # A board search for remote roles in India sometimes returns an empty or odd location string.
    j = make_job(**{**BASE, "location": "", "remote": False}, area="Remote")
    assert j and j["remote"] is False and j["area"] == "Remote"


def test_description_is_capped():
    j = make_job(**{**BASE, "description": "x" * 10_000})
    assert len(j["description"]) == 6000 and len(j["snippet"]) == 280


@pytest.mark.parametrize("text,years", [
    ("**Experience:** 1.5-3 years", 1.5), ("Experience- 7+years Location", 7), ("Experience: 0-1 Year", 0),
    ("5+ years of hands-on experience in Python", 5), ("minimum 3 years", 3), ("Backend (5-7) YOE, Core", 5),
    ("Years of Experience 5-8", 5), ("2-4 years of relevant experience", 2),
    ("We were founded 20 years ago", None), ("over 10 years, we have built", None), ("", None),
])
def test_years_required(text, years):
    assert years_required(text) == years


@pytest.mark.parametrize("title,mid", [("AI Engineer II", True), ("SDE-2", True), ("Software Engineer 2", True),
                                       ("Engineer I", False), ("Python 2 developer", False), ("Web 2.0 Engineer", False)])
def test_mid_level_titles(title, mid):
    assert bool(MID_LEVEL.search(title)) is mid
