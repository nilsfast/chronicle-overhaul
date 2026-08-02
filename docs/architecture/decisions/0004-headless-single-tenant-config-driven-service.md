# 4. Headless, single-tenant, config-file-driven service

Date: 2026-08-02

## Status

Accepted

## Context

Chronicle originally shipped as a multi-user product: a server-rendered
htmx/Jinja UI (`app/web`) alongside the JSON API, JWT-based login and
per-user ownership of calendars/profiles, and no way to configure a
profile's sync rules or scheduling behaviour other than through that UI or
ad-hoc API calls.

In practice Chronicle is run as a single, self-hosted instance per
deployment — there isn't a need for the product-style multi-user surface,
and maintaining a UI, registration flow, and per-user data isolation added
complexity without a corresponding benefit for that usage pattern. At the
same time, the sync side needed to grow: configurable sync rules beyond
renaming a field, a formal task-scheduling configuration, periodic
(interval-based) syncing, and a subscribable `.ics` output — none of which
fit naturally into a UI built around manual per-click actions.

## Decision

- Remove the server-rendered UI entirely (`app/web`, `app/static`).
  Chronicle is a headless JSON API service.
- Replace multi-user JWT auth with a single static `API_KEY`, checked via
  `Authorization: Bearer <API_KEY>`. There are no user accounts; the
  `User` model and all `owner_id`/`user_id` scoping were removed.
- Make a YAML config file (`chronicle.yaml`, see `chronicle.example.yaml`)
  the primary way to set up calendars, profiles, calendar sources, sync
  rules, and task-sync settings — applied on startup and via
  `POST /api/config/reload`, reconciled against the DB by matching each
  row's `slug` (create/update/delete to match the file; rows without a
  slug, i.e. created via the API, are left untouched). The REST API for
  these same resources still exists, but is the secondary/operational
  path (day-to-day actions: triggering a sync, managing tasks, fetching a
  feed token) rather than how a deployment is initially set up.

## Consequences

- Deployments are simpler to reason about and version-control: the whole
  sync configuration for an instance can live in one file, diffed and
  reviewed like code, rather than being implicit in whatever API calls
  were made against it over time.
- There is no multi-tenancy. Anyone who can deploy the instance and set
  `API_KEY` has full access to everything in it; running Chronicle for
  multiple, mutually-untrusted users is out of scope.
- The config file and the API can manage overlapping resource types
  (calendars, profiles) at the same time, distinguished only by whether a
  row has a `slug`. This is intentional (lets the API still be used for
  quick one-off setups) but means the two paths need to keep agreeing on
  that convention as the schema evolves.
