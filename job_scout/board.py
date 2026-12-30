"""Every current match, kept between runs, so a source that is blocked today
does not wipe its jobs off the page. Listing text is not stored, only what was
read out of it (skills, years, region)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from job_scout.dedup import normalize_url
from job_scout.models import Job

log = logging.getLogger(__name__)


def is_fresh(job: Job, max_age_days: int, now: datetime | None = None) -> bool:
    stamp = job.posted_at or job.first_seen
    if stamp is None:
        return True
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp >= (now or datetime.now(timezone.utc)) - timedelta(days=max_age_days)


class Board:
    def __init__(self, path: Path, max_age_days: int):
        self.path = Path(path)
        self.max_age_days = max_age_days
        self.jobs: dict[str, Job] = {}
        if self.path.exists():
            # Unreadable data must stop the run: carrying on would overwrite the board.
            for item in json.loads(self.path.read_text())["jobs"]:
                job = Job.model_validate(item)
                self.jobs[normalize_url(job.url)] = job

    def put(self, job: Job) -> None:
        self.jobs[normalize_url(job.url)] = job

    def remove(self, job: Job) -> None:
        self.jobs.pop(normalize_url(job.url), None)

    def prune(self) -> None:
        self.jobs = {k: j for k, j in self.jobs.items() if is_fresh(j, self.max_age_days)}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        items = [
            j.model_dump(mode="json", exclude={"description"}, exclude_defaults=True)
            for _, j in sorted(self.jobs.items())
        ]
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "jobs": items}, indent=1, ensure_ascii=False) + "\n")
        tmp.replace(self.path)
