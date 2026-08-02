# User Guide

Chronicle is a headless, config-driven calendar sync service: aggregate
multiple calendars into one, apply rules while syncing, expose the result
as a subscribable feed, and schedule tasks into free time.

## Features

- Connect multiple calendar sources (CalDAV, iCal)
- Aggregate events into one main calendar, with configurable rules
  (rename, exclude, shift time) applied per source
- Organize calendars using profiles
- Automatic syncing on an interval, or trigger manually via the API
- Subscribe to a profile's aggregated calendar as a `.ics` feed
- Smart scheduling: create tasks that get scheduled into free slots and
  synced to your calendar

## Configuring: the config file

Calendars, profiles, calendar sources, sync rules, and task-sync settings
are configured through a YAML file (`chronicle.yaml` by default — see
`chronicle.example.yaml` at the repo root for a full annotated example).
This is the primary way to set Chronicle up; the REST API exists mainly
for day-to-day operations (triggering a sync, managing tasks, fetching
your feed token) rather than initial setup.

1. Copy `chronicle.example.yaml` to `chronicle.yaml` and edit it.
2. Mount it into the `backend` container (see the commented `volumes:`
   line under `backend` in `compose.yaml`) and restart, **or**
3. Apply it without restarting:

   ```bash
   curl -X POST -H "Authorization: Bearer $API_KEY" \
     http://localhost:8000/api/config/reload
   ```

Every calendar/profile in the file has a `slug` — a stable name you pick.
Editing an entry and reapplying updates the same row; removing an entry
deletes it. Rows created via the API directly (no slug) are never touched
by a config reload, so the two approaches can coexist if needed.

### Example

```yaml
calendars:
  - slug: work-caldav
    type: caldav
    url: https://cal.example.com/dav/work/
    username: alice
    password: changeme

  - slug: uni-lectures
    type: ical
    url: https://timetable.example.edu/feed/wmke25a.ics

profiles:
  - slug: work
    name: Work
    main_calendar: work-caldav
    sync_interval_minutes: 30
    feed_enabled: true
    sources:
      - calendar: uni-lectures
        ruleset:
          - enabled: true
            conditions:
              - field: summary
                operator: contains
                value: "Lecture"
            actions:
              - type: set_field
                field: { name: summary, value: "Uni: Lecture" }
    task_sync:
      enabled: true
      horizon_days: 14
      work_start_hour: 9
      work_end_hour: 17
```

This defines one profile ("Work") whose main calendar is a CalDAV
calendar, aggregating a university lecture feed into it (renaming
lecture events as they're synced), syncing automatically every 30
minutes, with a public `.ics` feed and smart task scheduling enabled.

### Sync rules reference

Each source's `ruleset` is a list of rules. A rule has `conditions` (all
must match) and `actions` (run when they do):

**Conditions** — `field` is `summary`, `description`, or the computed
`duration_minutes`; `operator` is `contains` / `equals` / `starts_with` /
`ends_with` / `regex` for text fields, or `equals` / `gt` / `lt` / `gte` /
`lte` for `duration_minutes`.

**Actions**:
- `set_field` — `field: {name: summary|description, value: "..."}`
- `exclude` — drops the event from the sync entirely (`field: {}`)
- `shift_time` — offsets the event's start/end by N minutes:
  `field: {minutes: 15}` (negative to move earlier)

## Authentication

There are no user accounts — Chronicle is single-tenant. Every API
request (other than the `.ics` feed, which is secured by its own token
in the URL) needs `Authorization: Bearer <API_KEY>`, where `API_KEY` is
set by your admin in `.env`.

## Day-to-day via the API

- **Trigger a sync now**: `POST /api/profile/{id}/sync` (otherwise it
  runs automatically per `sync_interval_minutes`)
- **Manage tasks**: `GET/POST/PUT/DELETE /api/task` — tasks aren't part
  of the config file since they're day-to-day data, not setup
- **Get your feed URL**: `GET /api/profile/{id}` returns `feed_token`;
  subscribe to `http://<host>:8000/api/feed/{feed_token}.ics` from any
  calendar client
- Full endpoint reference: `http://localhost:8000/docs` (Swagger UI)

## Common Errors/Mistakes/Tips

- The main calendar of a profile must support CalDAV (Chronicle writes
  synced/scheduled events into it) — CalDAV sources can also be read from
  as calendar sources
- `feed_enabled: false` (or removing it) clears the feed token, breaking
  any previously shared subscribe URL
- If a config reload returns 400, the error message names the invalid
  slug reference — nothing is applied until it's fixed

# Questions?

Feel free to open Issues if you have any questions.
