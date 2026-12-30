"""LinkedIn via the public (logged-out) jobs-guest endpoints.

Search results come back as an HTML fragment of <li> cards. Descriptions are
not in the search response, so they are fetched lazily in `enrich()` only for
jobs that survive the keyword and location filters.
"""

from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime

import httpx
from bs4 import BeautifulSoup

from job_scout.models import Job, Source
from job_scout.scrapers.base import Scraper

SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"

_JOB_ID_RE = re.compile(r"(\d{6,})")


class LinkedInScraper(Scraper):
    """LinkedIn answers bursts with 429, so requests go one at a time with a pause.
    Once it blocks us we stop asking and keep whatever was already collected."""

    source = Source.LINKEDIN

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._lock = asyncio.Lock()
        self.blocked = False

    async def _paced_get(self, url: str, **kwargs) -> httpx.Response:
        async with self._lock:
            if self.blocked:
                raise RuntimeError("LinkedIn is blocking requests")
            try:
                resp = await self.get(url, **kwargs)
            except httpx.HTTPStatusError as exc:
                self.blocked = exc.response.status_code in (429, 999)
                raise
            await asyncio.sleep(self.settings.search.linkedin_delay_seconds)
            return resp

    async def scrape(self) -> list[Job]:
        s = self.settings.search
        searches = rotate([(q, loc) for q in self.settings.queries for loc in s.linkedin_locations], time.time())
        offsets = dict.fromkeys(searches, 0)
        jobs: list[Job] = []
        # First page of every search before anyone's second page, so a block
        # part-way through still leaves every kind of role covered.
        for _ in range(s.linkedin_pages):
            for search in list(offsets):
                params = {
                    "keywords": search[0],
                    "location": search[1],
                    "f_TPR": f"r{s.max_age_hours * 3600}",
                    "sortBy": "DD",
                    "start": offsets[search],
                }
                try:
                    resp = await self._paced_get(SEARCH_URL, params=params, attempts=4)
                except httpx.HTTPError as exc:
                    if not jobs:
                        raise
                    self.warning = f"stopped early after {len(jobs)} jobs: {type(exc).__name__}"
                    return jobs
                batch = parse_search_results(resp.text)
                jobs.extend(batch)
                offsets[search] += len(batch)
                if not batch:
                    del offsets[search]
        return jobs

    async def enrich(self, job: Job) -> Job:
        if job.description or not job.external_id or self.blocked:
            return job
        try:
            resp = await self._paced_get(DETAIL_URL.format(job_id=job.external_id), attempts=2)
        except Exception:
            return job
        description = parse_job_detail(resp.text)
        return job.model_copy(update={"description": description}) if description else job


def rotate(searches: list, now: float) -> list:
    """LinkedIn often cuts us off after about five requests. Leading with the other half
    every 12 hours lets the morning and evening runs cover all searches between them."""
    half = len(searches) // 2
    return searches[half:] + searches[:half] if int(now // 43200) % 2 else searches


def parse_search_results(html: str) -> list[Job]:
    soup = BeautifulSoup(html, "lxml")
    jobs: list[Job] = []
    for card in soup.select("div.base-card, div.job-search-card"):
        title_el = card.select_one(".base-search-card__title")
        link_el = card.select_one("a.base-card__full-link") or card.select_one("a[href*='/jobs/view/']")
        if not title_el or not link_el:
            continue

        urn = card.get("data-entity-urn", "")
        match = _JOB_ID_RE.search(urn) or _JOB_ID_RE.search(link_el.get("href", ""))
        job_id = match.group(1) if match else ""

        company_el = card.select_one(".base-search-card__subtitle")
        location_el = card.select_one(".job-search-card__location")
        time_el = card.select_one("time")

        posted_at = None
        if time_el and time_el.get("datetime"):
            try:
                posted_at = datetime.fromisoformat(time_el["datetime"])
            except ValueError:
                pass

        url = f"https://www.linkedin.com/jobs/view/{job_id}" if job_id else link_el["href"].split("?")[0]
        jobs.append(
            Job(
                source=Source.LINKEDIN,
                title=title_el.get_text(),
                url=url,
                company=company_el.get_text() if company_el else "",
                location=location_el.get_text() if location_el else "",
                posted_at=posted_at,
                external_id=job_id,
            )
        )
    return jobs


def parse_job_detail(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    body = soup.select_one(".show-more-less-html__markup") or soup.select_one(".description__text")
    if not body:
        return ""
    return body.get_text("\n", strip=True)
