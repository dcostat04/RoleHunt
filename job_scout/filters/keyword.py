"""Stage 1: cheap keyword pre-filter. Drops most irrelevant listings before any
network-heavy enrichment or LLM calls."""

from __future__ import annotations

import re

from job_scout.config import Keywords, Track
from job_scout.models import Job, Source

# Sources without a real job title (HN comments, tweets). A title-only check
# would miss them, and their headers often list several roles at once
# ("Senior Engineer, Product Manager"), so excludes are not applied either;
# the LLM sorts those out.
UNSTRUCTURED = {Source.HACKERNEWS, Source.TWITTER}


def _compile(terms: list[str]) -> re.Pattern[str] | None:
    cleaned = [t.strip().lower() for t in terms if t.strip()]
    if not cleaned:
        return None
    return re.compile(r"\b(?:" + "|".join(re.escape(t) for t in cleaned) + r")\b", re.IGNORECASE)


def _headline(job: Job) -> str:
    if job.source is Source.HACKERNEWS:
        # Roles are listed in the first line. The body matches far too much ("5 pm").
        return f"{job.title}\n{job.description.partition(chr(10))[0]}"
    return job.text_blob


class KeywordFilter:
    def __init__(self, config: Keywords):
        self.include = _compile(config.include)
        self.exclude = _compile(config.exclude)

    def matches(self, job: Job) -> bool:
        if job.source in UNSTRUCTURED:
            return self.include is None or bool(self.include.search(_headline(job)))
        title = job.title.lower()
        if self.include is not None and not self.include.search(title):
            return False
        if self.exclude is not None and self.exclude.search(title):
            return False
        return True

    def apply(self, jobs: list[Job]) -> list[Job]:
        return [j for j in jobs if self.matches(j)]


class TrackClassifier:
    """Assigns each job to the first track whose title rules match; drops the rest."""

    def __init__(self, tracks: list[Track], exclude_everywhere: list[str], spam: list[str] = ()):
        self.spam = _compile(list(spam))
        self.filters = [
            (t.id, KeywordFilter(Keywords(include=t.keywords.include,
                                          exclude=t.keywords.exclude + exclude_everywhere)))
            for t in tracks
        ]

    def apply(self, jobs: list[Job]) -> list[Job]:
        out = []
        for job in jobs:
            if self.spam and self.spam.search(job.title):
                continue
            track = next((tid for tid, f in self.filters if f.matches(job)), None)
            if track:
                out.append(job.model_copy(update={"track": track}))
        return out
