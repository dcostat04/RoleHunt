"""Build the web page: one static HTML file with the job data embedded."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from job_scout.config import Settings
from job_scout.digest import SOURCE_LABEL, sort_jobs
from job_scout.models import Job, RunStats
from job_scout.resume import GUIDES
from job_scout.skills import EDGE, REMOTE, REMOTE_ABROAD, SKILLS, UNKNOWN_REGION

ASSETS = Path(__file__).parent / "web"


def build(out_dir: Path, jobs: list[Job], stats: RunStats, settings: Settings) -> None:
    data = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "experience": settings.experience_years,
        "scored": stats.llm_scored or any(j.score is not None for j in jobs),
        "problems": [SOURCE_LABEL[s][0] for s in SOURCE_LABEL if s.value in stats.errors],
        "tracks": [{"id": t.id, "label": t.label, "guide": GUIDES.get(t.id)} for t in settings.tracks],
        "regions": [*settings.locations.regions, REMOTE, REMOTE_ABROAD, UNKNOWN_REGION],
        "edge": EDGE,
        "skills": SKILLS,
        "jobs": [_public(j) for j in sort_jobs(jobs)],
    }
    # "<" must not appear inside the script tag, or listing text could close it.
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    out_dir.mkdir(parents=True, exist_ok=True)
    template = (ASSETS / "index.html").read_text()
    (out_dir / "index.html").write_text(template.replace("__DATA__", payload))
    shutil.copytree(ASSETS / "vendor", out_dir / "vendor", dirs_exist_ok=True)


def _public(job: Job) -> dict:
    return {
        "title": job.title[:160], "company": job.company, "location": job.location, "url": job.url,
        "salary": job.salary, "source": SOURCE_LABEL[job.source][0], "track": job.track, "regions": job.regions,
        "skills": job.skills, "expMin": job.exp_min, "expMax": job.exp_max, "expGuess": job.exp_from_title,
        "detail": job.has_detail, "score": job.score, "reason": job.reason,
        "posted": job.posted_at.isoformat() if job.posted_at else None,
        "seen": job.first_seen.isoformat() if job.first_seen else None,
    }
