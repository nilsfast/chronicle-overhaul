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
- Subscribe to a profile's aggregated calendar as a `.ics` feed — the main
  calendar can be a real CalDAV server, or a `virtual` placeholder if you
  just want the feed and don't need write access anywhere
- Smart scheduling: create tasks that get scheduled into free slots and
  synced to your calendar (requires a real CalDAV calendar somewhere to
  write into)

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
    feed_token: "wk_9f2a1c7e4b6d8035f1a2c3e4b5d6a7f8"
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

### Virtual calendars (feed-only profiles)

A calendar with `type: virtual` has no `url`/`username`/`password` — it's
a placeholder, not a real connection. Use it as a profile's
`main_calendar` when you don't have (or don't want) a CalDAV server to
write synced events into, and only care about reading the merged result:

```yaml
calendars:
  - slug: uni-only
    type: virtual

profiles:
  - slug: uni
    name: University
    main_calendar: uni-only
    feed_token: "uni_3d5f7a9c1e2b4068a3c5e7f9b1d3a5c7"
    sources:
      - calendar: uni-lectures
```

Nothing is ever written to a virtual calendar — `POST /api/profile/{id}/sync`
becomes a no-op for it, and it can't be a `task_sync.target_calendar`
(there'd be nowhere to write the scheduled events). The `.ics` feed still
works exactly the same, computed on the fly from the profile's sources
each time it's requested.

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
- **Feed URL**: set `feed_token` in the config file (recommended, see
  above) or `POST /api/profile/{id}/feed/rotate` for profiles managed
  through the API instead; either way, subscribe to
  `http://<host>:8000/api/feed/{feed_token}.ics` from any calendar client
- Full endpoint reference: `http://localhost:8000/docs` (Swagger UI)

## Common Errors/Mistakes/Tips

- A profile's main calendar can be `caldav` (writable), `ical`
  (read-only), or `virtual` (no connection at all — feed-only, see
  above). Calendar *sources* can additionally only be `ical` today.
- `task_sync` needs a real `caldav` calendar to write scheduled events
  into — either the main calendar itself, or an explicit
  `target_calendar`. A config reload rejects `task_sync` on a profile
  whose resolved target isn't `caldav` (e.g. main calendar is `virtual`
  and no `target_calendar` override is set).
- Removing `feed_token` (or setting it to `null`) disables the feed,
  breaking any previously shared subscribe URL; changing its value
  rotates it the same way.
- If a config reload returns 400, the error message names the invalid
  slug reference (or other problem, e.g. a reused `feed_token`) — nothing
  is applied until it's fixed

# Questions?

Feel free to open Issues if you have any questions.
