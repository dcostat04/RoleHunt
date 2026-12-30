"""End-to-end run: scrape -> dedup -> filter -> score -> email -> remember."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import httpx

from job_scout import digest, site
from job_scout.board import Board, is_fresh
from job_scout.config import Settings
from job_scout.dedup import SeenStore, dedup_by_url, dedup_cross_source, normalize_url
from job_scout.emailer import send_email
from job_scout.filters import LLMScorer, LocationFilter, TrackClassifier
from job_scout.models import Job, RunStats, Source
from job_scout.scrapers import SCRAPERS, Scraper
from job_scout.skills import annotate, fits_experience

log = logging.getLogger(__name__)

DETAIL_RETRIES = 40  # per run


@dataclass
class RunOptions:
    dry_run: bool = False                 # don't send email or persist history
    use_llm: bool = True
    send_empty: bool = False              # send an email even when nothing matched
    sources: set[Source] | None = None    # restrict to these sources
    preview_path: Path | None = Path("out/digest.html")
    site_dir: Path | None = None
    alert_path: Path | None = None        # Markdown alert, written only when there is news


@dataclass
class RunResult:
    jobs: list[Job]                       # new matches this run
    stats: RunStats
    emailed: bool = False
    all_sources_failed: bool = False
    seen_saved: bool = False
    alerts: list[Job] = field(default_factory=list)  # new matches at the right experience level
    notes: list[str] = field(default_factory=list)


async def run(settings: Settings, options: RunOptions | None = None) -> RunResult:
    options = options or RunOptions()
    stats = RunStats()

    limits = httpx.Limits(max_connections=settings.http.max_concurrency * 2)
    timeout = httpx.Timeout(settings.http.timeout_seconds)
    async with httpx.AsyncClient(timeout=timeout, limits=limits, follow_redirects=True, http2=False) as client:
        semaphore = asyncio.Semaphore(settings.http.max_concurrency)
        scrapers = _build_scrapers(client, settings, semaphore, options.sources)

        # --- Scrape every source concurrently ----------------------------------
        results = await asyncio.gather(*(s.run() for s in scrapers.values()))
        raw: list[Job] = []
        for r in results:
            stats.scraped[r.source.value] = len(r.jobs)
            if r.error:
                stats.errors[r.source.value] = r.error
            if r.skipped:
                stats.skipped[r.source.value] = r.skipped
            raw.extend(r.jobs)
        attempted = [r for r in results if not r.skipped]
        all_failed = bool(attempted) and all(r.error and not r.jobs for r in attempted)

        # --- Dedup layer 1 + 3 + 2 ------------------------------------------------
        jobs = dedup_by_url(raw)
        stats.after_url_dedup = len(jobs)

        store = SeenStore(settings.dedup.history_file, settings.dedup.retention_days)
        jobs = store.filter_unseen(jobs)
        stats.after_history = len(jobs)
        new_this_run = list(jobs)

        jobs = [j for j in jobs if j.url.startswith(("https://", "http://"))
                and is_fresh(j, settings.search.max_job_age_days)]
        jobs = dedup_cross_source(jobs)
        stats.after_cross_source = len(jobs)

        # --- Filter stage 1 + 2 --------------------------------------------------
        jobs = TrackClassifier(settings.tracks, settings.exclude_everywhere, settings.spam).apply(jobs)
        stats.after_keyword = len(jobs)

        location_filter = LocationFilter(settings.locations)
        jobs = location_filter.apply(jobs)

        # Fetch full descriptions only for survivors, then re-check location
        # since a description can reveal e.g. "US only".
        regions = settings.locations.regions
        jobs = await _enrich(jobs, scrapers)
        jobs = [annotate(j, regions) for j in location_filter.apply(jobs)]
        stats.after_location = len(jobs)

        # Listings whose text could not be read last time get another try.
        board = Board(settings.dedup.board_file, settings.search.max_job_age_days)
        board.prune()
        _refresh(board, raw, regions)
        no_detail = [j for j in board.jobs.values() if not j.has_detail and j.source is Source.LINKEDIN]
        for job in await _enrich(no_detail[:DETAIL_RETRIES], scrapers):
            if job.description:
                board.put(annotate(job, regions))

        # --- Filter stage 3: LLM ---------------------------------------------------
        unresolved: set[str] = set()
        api_key = settings.secrets.gemini_api_key
        # Board jobs listed before a key existed, or during an outage, are scored too.
        unscored = [j for j in board.jobs.values() if j.score is None]
        if options.use_llm and api_key and (jobs or unscored):
            scorer = LLMScorer(client, settings.llm, api_key, settings.profile)
            scored = await scorer.score(jobs)
            stats.llm_scored = any(j.score is not None for j in scored)
            unresolved = {normalize_url(j.url) for j in jobs} - {normalize_url(j.url) for j in scored}
            jobs = scorer.keep(scored)
            for job in await scorer.score([_with_summary(j) for j in unscored]):
                if job.score is not None:
                    stats.llm_scored = True
                    board.put(job) if scorer.keep([job]) else board.remove(job)
        else:
            if options.use_llm and not api_key:
                log.warning("GEMINI_API_KEY not set: skipping LLM scoring")
            if not settings.llm.fail_open and options.use_llm:
                unresolved = {normalize_url(j.url) for j in jobs}
                jobs = []
        stats.after_llm = len(jobs)

    now = datetime.now(timezone.utc).replace(microsecond=0)
    jobs = digest.sort_jobs([j.model_copy(update={"first_seen": now}) for j in jobs])
    for job in jobs:
        board.put(job)
    result = RunResult(jobs=jobs, stats=stats, all_sources_failed=all_failed)
    log.info("Stats: %s", stats.model_dump_json())

    # --- Page, then alerts for new jobs at the right level -------------------------
    if options.site_dir:
        site.build(options.site_dir, list(board.jobs.values()), stats, settings)
        log.info("Wrote page with %d jobs to %s", len(board.jobs), options.site_dir)

    alerts = [j for j in jobs if fits_experience(j, settings.experience_years)]
    result.alerts = alerts
    shown = alerts[: settings.email.max_jobs]
    subject = digest.subject(settings.email.subject_prefix, alerts)
    html = digest.render_html(shown, stats, settings.tracks, total=len(alerts))
    text = digest.render_text(shown, stats)

    if options.preview_path:
        options.preview_path.parent.mkdir(parents=True, exist_ok=True)
        options.preview_path.write_text(html)
        log.info("Wrote preview to %s", options.preview_path)

    if options.dry_run:
        result.notes.append("dry run: no alerts sent, history not saved")
        return result

    if options.alert_path and alerts:
        options.alert_path.parent.mkdir(parents=True, exist_ok=True)
        options.alert_path.write_text(digest.render_markdown(shown, settings.tracks, total=len(alerts)))

    if settings.secrets.email_unconfigured:
        result.notes.append("email not set up: skipped")
    elif alerts or options.send_empty:
        await send_email(settings.secrets, subject, text, html)  # raises on failure
        result.emailed = True
        log.info("Emailed %d jobs to %s recipient(s)", len(shown), len(settings.secrets.email_to))
    else:
        result.notes.append("nothing new matched; no email sent")

    # --- Remember everything processed this run (only after alerts succeeded) -----
    # Jobs the LLM never returned are left unmarked so they get another chance.
    to_mark = [j for j in new_this_run if normalize_url(j.url) not in unresolved]
    store.mark(to_mark)
    pruned = store.prune()
    store.save()
    board.save()
    result.seen_saved = True
    log.info("History: marked %d, pruned %d, total %d", len(to_mark), pruned, len(store.entries))
    return result


def _refresh(board: Board, raw: list[Job], regions: dict[str, list[str]]) -> None:
    """Re-read listed jobs from today's scrape, so edits and better parsing show up."""
    for fresh in dedup_by_url(raw):
        old = board.jobs.get(normalize_url(fresh.url))
        if old is None or not fresh.description:
            continue
        kept = {f: getattr(old, f) for f in ("track", "score", "reason", "also_seen_on", "first_seen")}
        if " / " in old.location:  # merged from several cities
            kept["location"] = old.location
        board.put(annotate(fresh.model_copy(update=kept), regions))


def _with_summary(job: Job) -> Job:
    """The board does not keep listing text; give the LLM what was read out of it."""
    if job.description:
        return job
    years = f"Experience: {job.exp_min}+ years. " if job.exp_min is not None else ""
    return job.model_copy(update={"description": f"{years}Skills: {', '.join(job.skills) or 'not known'}"})


def _build_scrapers(
    client: httpx.AsyncClient,
    settings: Settings,
    semaphore: asyncio.Semaphore,
    only: set[Source] | None,
) -> dict[Source, Scraper]:
    enabled = settings.sources.model_dump()
    scrapers: dict[Source, Scraper] = {}
    for source, cls in SCRAPERS.items():
        if only is not None and source not in only:
            continue
        if only is None and not enabled.get(source.value, False):
            continue
        scrapers[source] = cls(client, settings, semaphore)
    return scrapers


async def _enrich(jobs: list[Job], scrapers: dict[Source, Scraper]) -> list[Job]:
    async def one(job: Job) -> Job:
        scraper = scrapers.get(job.source)
        return await scraper.enrich(job) if scraper else job

    return list(await asyncio.gather(*(one(j) for j in jobs)))
