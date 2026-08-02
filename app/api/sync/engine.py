import datetime
import hashlib
import logging
import re

from icalendar import vDatetime

from api.sync.sources import IcsSource, LocalSource, BaseSource
from api.sync.targets import CaldavTarget, LocalTarget
from api.sync.types import Action, Condition, NormalizedEvent, Rule
from api.profiles.schemas import Profile, Source

# Rules are user-configured (via JSON ruleset), so field names must be
# allow-listed rather than passed straight into getattr/setattr. Only the
# string fields are exposed as set_field targets — uid is overwritten by the
# sync engine right after rules run anyway, and dtstart/dtend are only
# reachable via the dedicated shift_time action below (they need iCalendar
# type wrapping to serialize correctly, unlike plain text fields).
RULE_EDITABLE_FIELDS = {"summary", "description"}

# Read-only, derived field usable in rule *conditions* only — there's no
# set_field target for it, it's computed from dtstart/dtend.
DURATION_FIELD = "duration_minutes"

STRING_OPERATORS = {"contains", "equals", "starts_with", "ends_with", "regex"}
NUMERIC_OPERATORS = {"equals", "gt", "lt", "gte", "lte"}


def _event_duration_minutes(event: NormalizedEvent) -> float:
    return (event.dtend - event.dtstart).total_seconds() / 60


def evaluate_condition(event: NormalizedEvent, condition: Condition) -> bool:
    if condition.field in RULE_EDITABLE_FIELDS:
        if condition.operator not in STRING_OPERATORS:
            logging.warning(
                f"Ignoring unsupported operator for field {condition.field!r}: {condition.operator}"
            )
            return False
        field_value = getattr(event, condition.field, "")
        match condition.operator:
            case "contains":
                return condition.value in field_value
            case "equals":
                return condition.value == field_value
            case "starts_with":
                return field_value.startswith(condition.value)
            case "ends_with":
                return field_value.endswith(condition.value)
            case "regex":
                return re.search(condition.value, field_value) is not None
        return False

    if condition.field == DURATION_FIELD:
        if condition.operator not in NUMERIC_OPERATORS:
            logging.warning(
                f"Ignoring unsupported operator for field {condition.field!r}: {condition.operator}"
            )
            return False
        try:
            target = float(condition.value)
        except ValueError:
            logging.warning(
                f"Ignoring {DURATION_FIELD} condition with non-numeric value: {condition.value!r}"
            )
            return False
        actual = _event_duration_minutes(event)
        match condition.operator:
            case "equals":
                return actual == target
            case "gt":
                return actual > target
            case "lt":
                return actual < target
            case "gte":
                return actual >= target
            case "lte":
                return actual <= target
        return False

    logging.warning(f"Ignoring rule condition on unsupported field: {condition.field}")
    return False


def apply_actions(
    event: NormalizedEvent, actions: list[Action]
) -> tuple[NormalizedEvent, bool]:
    excluded = False
    for action in actions:
        match action.type:
            case "set_field":
                print("Running set event action")
                field_name = action.field.get("name")
                if field_name not in RULE_EDITABLE_FIELDS:
                    logging.warning(
                        f"Ignoring rule action on unsupported field: {field_name}"
                    )
                    continue
                setattr(event, field_name, action.field["value"])
            case "redact":
                field_name = action.field.get("name")
                if field_name not in RULE_EDITABLE_FIELDS:
                    logging.warning(
                        f"Ignoring rule action on unsupported field: {field_name}"
                    )
                    continue
                setattr(event, field_name, "Busy")
            case "shift_time":
                minutes = action.field.get("minutes")
                if not isinstance(minutes, (int, float)):
                    logging.warning(
                        f"Ignoring shift_time action with invalid minutes: {minutes!r}"
                    )
                    continue
                delta = datetime.timedelta(minutes=minutes)
                event.dtstart = event.dtstart + delta
                event.dtend = event.dtend + delta
            case "exclude":
                excluded = True
            case _:
                logging.warning(
                    f"Ignoring rule action of unsupported type: {action.type}"
                )
    return event, excluded


def apply_rules(event: NormalizedEvent, rules: list[Rule]) -> NormalizedEvent | None:
    """Returns the (possibly modified) event, or None if a rule excluded it."""
    for rule in rules:
        if not rule.enabled:
            continue

        if all(evaluate_condition(event, cond) for cond in rule.conditions):
            event, excluded = apply_actions(event, rule.actions)
            if excluded:
                return None
    return event


def hash_event(event: NormalizedEvent) -> str:
    canonical = (
        event.uid,
        event.summary,
        event.description,
        event.dtstart.isoformat(),
        event.dtend.isoformat(),
    )

    logging.debug(f"Canonical representation for hashing: {canonical}")

    return hashlib.sha256(repr(canonical).encode()).hexdigest()


class SyncEngine:
    def __init__(self, config: Profile):
        assert config.main_calendar is not None, (
            "Main calendar configuration is required"
        )
        logging.info(
            f"Initializing SyncEngine for destination: "
            f"{config.main_calendar.url or config.main_calendar.id}"
        )
        self.sources: list[tuple[BaseSource, Source]] = []
        for source in config.calendar_sources:
            if source.calendar.type == "ical":
                assert source.calendar.url is not None, (
                    "non-local calendars always have a url (enforced at the "
                    "Calendar/ConfigCalendar validation layer)"
                )
                self.sources.append((IcsSource(source.calendar.url), source))
                logging.info(f"Added ICS source: {source.calendar.url}")
            elif source.calendar.type == "local":
                self.sources.append((LocalSource(source.calendar.id), source))
                logging.info(f"Added local source: {source.calendar.id}")
            else:
                logging.error(f"Unsupported source type: {source.calendar.type}")
                raise ValueError(f"Unsupported source type: {source.calendar.type}")

        self.target: CaldavTarget | LocalTarget
        if config.main_calendar.type == "caldav":
            assert config.main_calendar.url is not None, (
                "non-local calendars always have a url (enforced at the "
                "Calendar/ConfigCalendar validation layer)"
            )
            self.target = CaldavTarget(
                config.main_calendar.url,
                config.main_calendar.username,
                config.main_calendar.password,
            )
        elif config.main_calendar.type == "local":
            self.target = LocalTarget(config.main_calendar.id)
        else:
            raise ValueError(
                f"Unsupported main_calendar type: {config.main_calendar.type}"
            )

    def run(self):
        logging.info("Starting sync run...")
        dest_index = self.target.build_index()
        all_source_uids: set[str] = set()

        for source, source_config in self.sources:
            logging.info(
                f"Processing source: "
                f"{source_config.calendar.url or source_config.calendar.id}"
            )
            source_events = source.fetch()

            for norm_event, source_event in source_events:
                # Generate our own UID based on a hash of the event's canonical data
                our_uid = str(norm_event.uid) + "@" + source_config.id + ".chronicle"
                original_dtstart, original_dtend = norm_event.dtstart, norm_event.dtend

                # Apply rules to get the final event data that we want to represent in the destination calendar
                final_event = apply_rules(norm_event, source_config.ruleset)
                if final_event is None:
                    # `exclude` action fired: don't add our_uid to
                    # all_source_uids, so the deletion pass below removes it
                    # from the destination if it was synced there before.
                    logging.info(f"Excluding event UID={our_uid} per rule action")
                    continue

                all_source_uids.add(our_uid)

                # Set our own UID in both the normalized event and the raw iCal component
                final_event.uid = our_uid
                source_event["UID"] = our_uid

                # Hash the final event data to detect changes later
                final_hash = hash_event(final_event)

                # apply the final event data to the raw iCal component for updating/creating
                source_event["SUMMARY"] = final_event.summary
                source_event["DESCRIPTION"] = final_event.description
                # Only touch DTSTART/DTEND if a shift_time rule actually
                # changed them — plain assignment of a python datetime
                # serializes to a non-RFC5545 value, so it needs explicit
                # vDatetime wrapping, and there's no reason to touch it when
                # nothing shifted (keeps all-day/untouched events as-is).
                if final_event.dtstart != original_dtstart:
                    source_event["DTSTART"] = vDatetime(final_event.dtstart)
                if final_event.dtend != original_dtend:
                    source_event["DTEND"] = vDatetime(final_event.dtend)
                source_event["X-CHRONICLE-SOURCE"] = source_config.id
                source_event["X-CHRONICLE"] = True

                if our_uid in dest_index:
                    dest = dest_index[our_uid]
                    dest_hash = hash_event(dest["event"])

                    logging.debug(f"Source event: {final_event}")
                    logging.debug(f"Destination event: {dest['event']}")

                    logging.debug(
                        f"Comparing event UID={our_uid}: source hash={final_hash} vs dest hash={dest_hash}"
                    )

                    if final_hash != dest_hash:
                        logging.info(
                            f"Updating event UID={our_uid} due to hash mismatch"
                        )
                        self.target.update_raw(dest["href"], source_event)
                    else:
                        logging.info(f"Event UID={our_uid} unchanged")
                else:
                    logging.info(f"Creating new event UID={our_uid}")
                    self.target.create(source_event)

        # Deletions: remove any chronicle-managed destination event that is no
        # longer produced by any currently configured source — either because
        # the source dropped the event, or because the source itself was
        # removed from the profile. UIDs are namespaced per source
        # (`{event_uid}@{source_id}.chronicle`), so a single membership check
        # against the combined set of UIDs seen this run is equivalent to
        # checking against that event's owning source alone. `source_id` on
        # the index entry (the X-CHRONICLE-SOURCE tag) was already captured
        # by build_index(), so no extra network calls are needed here.
        # Events without that tag were not created by Chronicle and are left
        # untouched.
        for uid, dest in dest_index.items():
            if uid in all_source_uids:
                continue
            if dest["source_id"]:
                logging.info(
                    f"Deleting event UID={uid} (source={dest['source_id']}) no longer present in its source"
                )
                self.target.delete(dest["href"])

        logging.info("Sync run complete.")
