import logging
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.db.models import (
    Calendar,
    CalendarProfile,
    CalendarSource,
    TaskSyncConfig,
)
from api.config.file_schemas import ConfigFile, ConfigCalendar, ConfigProfile


class ConfigError(ValueError):
    """A config file referenced something invalid (e.g. an unknown calendar slug)."""


def _upsert_calendar(db: Session, cfg: ConfigCalendar) -> Calendar:
    calendar = db.query(Calendar).filter(Calendar.slug == cfg.slug).first()
    if calendar is None:
        calendar = Calendar(slug=cfg.slug)
        db.add(calendar)
    calendar.type = cfg.type
    calendar.url = cfg.url
    calendar.username = cfg.username
    calendar.password = cfg.password
    return calendar


def _reconcile_sources(
    db: Session,
    profile: CalendarProfile,
    cfg: ConfigProfile,
    calendars_by_slug: dict[str, Calendar],
) -> None:
    existing_by_calendar_id = {s.calendar_id: s for s in profile.calendar_sources}
    seen_calendar_ids: set[str] = set()

    for source_cfg in cfg.sources:
        source_calendar = calendars_by_slug.get(source_cfg.calendar)
        if source_calendar is None:
            raise ConfigError(
                f"Profile {cfg.slug!r} source references unknown calendar "
                f"slug {source_cfg.calendar!r}"
            )
        seen_calendar_ids.add(source_calendar.id)
        ruleset_data = [rule.model_dump() for rule in source_cfg.ruleset]

        source = existing_by_calendar_id.get(source_calendar.id)
        if source is None:
            db.add(
                CalendarSource(
                    profile_id=profile.id,
                    calendar_id=source_calendar.id,
                    ruleset=ruleset_data,
                )
            )
        else:
            source.ruleset = ruleset_data

    for calendar_id, source in existing_by_calendar_id.items():
        if calendar_id not in seen_calendar_ids:
            db.delete(source)


def _reconcile_task_sync(
    db: Session,
    profile: CalendarProfile,
    cfg: ConfigProfile,
    main_calendar: Calendar,
    calendars_by_slug: dict[str, Calendar],
) -> None:
    if cfg.task_sync is None:
        if profile.task_sync_config is not None:
            db.delete(profile.task_sync_config)
        return

    target_calendar = main_calendar
    if cfg.task_sync.target_calendar is not None:
        target = calendars_by_slug.get(cfg.task_sync.target_calendar)
        if target is None:
            raise ConfigError(
                f"Profile {cfg.slug!r} task_sync references unknown calendar "
                f"slug {cfg.task_sync.target_calendar!r}"
            )
        target_calendar = target

    if target_calendar.type not in ("caldav", "local"):
        raise ConfigError(
            f"Profile {cfg.slug!r} task_sync target calendar "
            f"{target_calendar.slug!r} must be writable (caldav or local, "
            f"got {target_calendar.type!r}) — Chronicle writes scheduled "
            "task events into it"
        )

    task_sync = profile.task_sync_config
    if task_sync is None:
        task_sync = TaskSyncConfig(profile_id=profile.id)
        db.add(task_sync)

    task_sync.enabled = cfg.task_sync.enabled
    task_sync.target_calendar_id = target_calendar.id
    task_sync.horizon_days = cfg.task_sync.horizon_days
    task_sync.work_start_hour = cfg.task_sync.work_start_hour
    task_sync.work_end_hour = cfg.task_sync.work_end_hour


def _upsert_profile(
    db: Session, cfg: ConfigProfile, calendars_by_slug: dict[str, Calendar]
) -> CalendarProfile:
    main_calendar = calendars_by_slug.get(cfg.main_calendar)
    if main_calendar is None:
        raise ConfigError(
            f"Profile {cfg.slug!r} references unknown main_calendar slug "
            f"{cfg.main_calendar!r}"
        )

    profile = db.query(CalendarProfile).filter(CalendarProfile.slug == cfg.slug).first()
    is_new = profile is None
    if is_new:
        profile = CalendarProfile(slug=cfg.slug)

    profile.name = cfg.name
    profile.main_calendar_id = main_calendar.id

    if is_new:
        db.add(profile)
        db.flush()  # need profile.id for sources/task_sync below

    if cfg.sync_interval_minutes is None:
        profile.sync_interval_minutes = None
        profile.next_sync_at = None
    else:
        profile.sync_interval_minutes = cfg.sync_interval_minutes
        if profile.next_sync_at is None:
            profile.next_sync_at = datetime.now(timezone.utc)

    # The config file is the source of truth for the token: setting/changing
    # it here rotates the feed URL, clearing it disables the feed — same
    # effect as POST /api/profile/{id}/feed/rotate or DELETE, just declared
    # upfront instead of round-tripping through the API to learn it.
    profile.feed_token = cfg.feed_token

    _reconcile_sources(db, profile, cfg, calendars_by_slug)
    _reconcile_task_sync(db, profile, cfg, main_calendar, calendars_by_slug)

    return profile


def apply_config(db: Session, config: ConfigFile) -> None:
    """Reconcile the DB to match `config`.

    Only rows with a non-null `slug` are managed here — calendars/profiles
    created directly via the API (no slug) are left untouched, so the two
    management modes can coexist. Raises ConfigError (and rolls back) on
    any invalid reference; never partially applies a bad config.
    """
    try:
        seen_feed_tokens: dict[str, str] = {}
        for profile_cfg in config.profiles:
            if profile_cfg.feed_token is None:
                continue
            clashing_slug = seen_feed_tokens.get(profile_cfg.feed_token)
            if clashing_slug is not None:
                raise ConfigError(
                    f"feed_token is reused by profiles {clashing_slug!r} and "
                    f"{profile_cfg.slug!r} — each profile needs its own token"
                )
            seen_feed_tokens[profile_cfg.feed_token] = profile_cfg.slug

        calendars_by_slug: dict[str, Calendar] = {}
        for cal_cfg in config.calendars:
            calendars_by_slug[cal_cfg.slug] = _upsert_calendar(db, cal_cfg)
        db.flush()  # need calendar.id populated for profile/source references

        for profile_cfg in config.profiles:
            _upsert_profile(db, profile_cfg, calendars_by_slug)
        db.flush()

        seen_profile_slugs = {p.slug for p in config.profiles}
        for profile in db.query(CalendarProfile).filter(
            CalendarProfile.slug.isnot(None)
        ):
            if profile.slug not in seen_profile_slugs:
                logging.info(f"Deleting profile no longer in config: {profile.slug}")
                db.delete(profile)
        db.flush()

        seen_calendar_slugs = {c.slug for c in config.calendars}
        for calendar in db.query(Calendar).filter(Calendar.slug.isnot(None)):
            if calendar.slug not in seen_calendar_slugs:
                logging.info(f"Deleting calendar no longer in config: {calendar.slug}")
                db.delete(calendar)

        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # Most likely a feed_token colliding with a profile created via the
        # API (not caught by the check above, which only looks within this
        # config file) — surface it the same way as a bad slug reference
        # rather than a raw 500.
        raise ConfigError(f"Config could not be applied: {exc.orig}") from exc
    except Exception:
        db.rollback()
        raise
