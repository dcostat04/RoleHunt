from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from job_scout import digest, site
from job_scout.board import is_fresh
from job_scout.config import Settings
from job_scout.dedup import dedup_cross_source
from job_scout.filters import LocationFilter, TrackClassifier
from job_scout.models import Job, RunStats, Source
from job_scout.resume import GUIDES
from job_scout.skills import SKILLS, find_experience, find_regions, find_skills, fits_experience

CONFIG = Settings.load(Path(__file__).parent.parent / "config.yaml")
REGIONS = CONFIG.locations.regions


def job(title="Business Analyst", **kw):
    return Job(**{"source": Source.LINKEDIN, "title": title, "company": "Acme", "url": "https://example.com/1", **kw})


@pytest.mark.parametrize("title,track", [
    ("Senior Product Manager", "product"),
    ("Business Analyst - Payments", "analyst"),
    ("Strategy Consultant", "consultant"),
    ("Associate, Founder's Office", "strategist"),
    ("Manager - Strategy & Operations", "strategist"),
    ("SAP Consultant", None),
    ("Social Media Strategist", None),
    ("Business Analyst Intern", None),
    ("Recruitment Consultant", None),
])
def test_tracks(title, track):
    out = TrackClassifier(CONFIG.tracks, CONFIG.exclude_everywhere).apply([job(title)])
    assert [j.track for j in out] == ([track] if track else [])


def test_hn_body_mentions_do_not_count():
    hn = job("Platform Engineer", source=Source.HACKERNEWS, description="Acme | Platform Engineer\nCall us at 5 pm about strategy")
    assert TrackClassifier(CONFIG.tracks, CONFIG.exclude_everywhere).apply([hn]) == []


@pytest.mark.parametrize("location,regions", [
    ("Bengaluru, Karnataka, India", ["Bengaluru"]),
    ("Gurugram, Haryana, India", ["Delhi NCR"]),
    ("Mumbai / Pune", ["Mumbai", "Pune"]),
    ("India", ["Elsewhere in India"]),
    ("Remote, Bengaluru", ["Bengaluru", "Remote"]),
    ("Remote", ["Remote"]),
    ("Remote, Brooklyn", ["Remote (based abroad)"]),
    ("", ["Location not stated"]),
])
def test_regions(location, regions):
    assert find_regions(job(location=location), REGIONS) == regions


def test_region_places_are_allowed_locations():
    assert LocationFilter(CONFIG.locations).matches(job(location="Pune"))


@pytest.mark.parametrize("title,text,expected", [
    ("Business Analyst", "We need 3-5 years of experience in BFSI", (3, 5, False)),
    ("Business Analyst", "Experience: 4+ yrs", (4, None, False)),
    ("Business Analyst", "For over 20 years we have built experience. Minimum 2 years experience", (2, None, False)),
    ("Principal Product Manager", "", (8, None, True)),
    ("Chief of Staff", "", (None, None, False)),
    ("Business Analyst", "", (None, None, False)),
])
def test_experience(title, text, expected):
    assert find_experience(title, text) == expected


def test_fits_experience():
    assert fits_experience(job(exp_min=5), 4) and not fits_experience(job(exp_min=8), 4)
    assert fits_experience(job(), 4) and not fits_experience(job(exp_min=0, exp_max=1), 4)


def test_skills_and_guides_agree():
    assert find_skills("Write BRDs, run UAT and build Power BI dashboards. Excel at teamwork.") == ["Power BI", "BRD", "UAT", "Dashboards"]
    assert {t.id for t in CONFIG.tracks} == set(GUIDES)
    assert all(s in SKILLS for g in GUIDES.values() for s in g["core"])


def test_old_jobs_are_stale():
    now = datetime.now(timezone.utc)
    assert not is_fresh(job(posted_at=now - timedelta(days=31)), 30)
    assert is_fresh(job(posted_at=now - timedelta(days=2)), 30)


def test_same_role_in_two_cities_keeps_both():
    out = dedup_cross_source([job(location="Pune"), job(location="Chennai", url="https://example.com/2")])
    assert len(out) == 1 and find_regions(out[0], REGIONS) == ["Pune", "Chennai"]


def test_listing_text_cannot_break_the_page_or_alert(tmp_path):
    bad = job("</script><script>alert(1)</script> @someone [x](y)", track="analyst")
    site.build(tmp_path, [bad], RunStats(), CONFIG)
    assert "</script><script>alert" not in (tmp_path / "index.html").read_text()
    md = digest.render_markdown([bad], CONFIG.tracks, 1)
    assert "@someone" not in md and "[x](y)" not in md and "<script>" not in md.replace("\\<", "")


def test_linkedin_searches_alternate_between_morning_and_evening():
    from job_scout.scrapers.linkedin import rotate
    morning, evening = 2.5 * 3600, 12.5 * 3600  # the two scheduled times, UTC
    assert {rotate([1, 2, 3, 4], morning)[0], rotate([1, 2, 3, 4], evening)[0]} == {1, 3}


def test_commission_only_posts_are_dropped_from_every_source():
    posts = [job("Commission-only Closer - Business Consulting", source=s) for s in (Source.HACKERNEWS, Source.LINKEDIN)]
    assert TrackClassifier(CONFIG.tracks, CONFIG.exclude_everywhere, CONFIG.spam).apply(posts) == []


def test_board_jobs_pick_up_new_details(tmp_path):
    from job_scout.board import Board
    from job_scout.pipeline import _refresh
    board = Board(tmp_path / "b.json", 30)
    board.put(job(track="analyst", score=8, first_seen=datetime.now(timezone.utc)))
    _refresh(board, [job(description="Experience: 3+ years")], REGIONS)
    kept, = board.jobs.values()
    assert (kept.exp_min, kept.track, kept.score) == (3, "analyst", 8)
