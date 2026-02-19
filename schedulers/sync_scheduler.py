"""APScheduler background jobs — polls cloud sources every 5 minutes."""
from __future__ import annotations

from pathlib import Path

import toml
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from loguru import logger

_settings = toml.load(Path(__file__).parents[1] / "config" / "settings.toml")
_INTERVAL = _settings["sync"]["interval_minutes"]

_scheduler: BackgroundScheduler | None = None


def _sync_gdrive() -> None:
    try:
        from indexers.gdrive_indexer import sync_gdrive
        sync_gdrive()
    except Exception as exc:
        logger.error(f"Scheduled GDrive sync failed: {exc}")


def _sync_gmail() -> None:
    try:
        from indexers.gmail_indexer import sync_gmail
        sync_gmail()
    except Exception as exc:
        logger.error(f"Scheduled Gmail sync failed: {exc}")


def _sync_dropbox() -> None:
    try:
        from indexers.dropbox_indexer import sync_dropbox
        sync_dropbox()
    except Exception as exc:
        logger.error(f"Scheduled Dropbox sync failed: {exc}")


def start_scheduler() -> BackgroundScheduler:
    """Start the background sync scheduler. Safe to call multiple times (idempotent)."""
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return _scheduler

    _scheduler = BackgroundScheduler(daemon=True)

    trigger = IntervalTrigger(minutes=_INTERVAL)

    _scheduler.add_job(
        _sync_gdrive,
        trigger=trigger,
        id="gdrive_sync",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    _scheduler.add_job(
        _sync_gmail,
        trigger=trigger,
        id="gmail_sync",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    _scheduler.add_job(
        _sync_dropbox,
        trigger=trigger,
        id="dropbox_sync",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )

    _scheduler.start()
    logger.info(f"Sync scheduler started (interval: {_INTERVAL} min)")
    return _scheduler


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Sync scheduler stopped")
