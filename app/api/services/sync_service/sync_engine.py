import hashlib
import logging
import re

from api.services.sync_service.sources import IcsSource, BaseSource
from api.services.sync_service.targets import CaldavTarget
from api.schemas.sync_service import NormalizedEvent


from api.schemas import Profile, Source, Condition, Action, Rule

# Rules are user-configured (via JSON ruleset), so field names must be
# allow-listed rather than passed straight into getattr/setattr. Only the
# string fields are exposed — dtstart/dtend/uid aren't valid targets for the
# string-only operators below, and uid is overwritten by the sync engine
# right after rules run anyway.
RULE_EDITABLE_FIELDS = {"summary", "description"}


def evaluate_condition(event: NormalizedEvent, condition: Condition) -> bool:
    if condition.field not in RULE_EDITABLE_FIELDS:
        logging.warning(
            f"Ignoring rule condition on unsupported field: {condition.field}"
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


def apply_actions(event: NormalizedEvent, actions: list[Action]) -> NormalizedEvent:
    for action in actions:
        match action.type:
            case "set_field":
                field_name = action.field.get("name")
                if field_name not in RULE_EDITABLE_FIELDS:
                    logging.warning(
                        f"Ignoring rule action on unsupported field: {field_name}"
                    )
                    continue
                setattr(event, field_name, action.field["value"])
    return event


def apply_rules(event: NormalizedEvent, rules: list[Rule]) -> NormalizedEvent:
    for rule in rules:
        if not rule.enabled:
            continue

        if all(evaluate_condition(event, cond) for cond in rule.conditions):
            event = apply_actions(event, rule.actions)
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
            f"Initializing SyncEngine for destination: {config.main_calendar.url}"
        )
        self.sources: list[tuple[BaseSource, Source]] = []
        for source in config.calendar_sources:
            if source.calendar.type == "ical":
                self.sources.append((IcsSource(source.calendar.url), source))
                logging.info(f"Added ICS source: {source.calendar.url}")
            else:
                logging.error(f"Unsupported source type: {source.calendar.type}")
                raise ValueError(f"Unsupported source type: {source.calendar.type}")
        self.target = CaldavTarget(
            config.main_calendar.url,
            config.main_calendar.username,
            config.main_calendar.password,
        )

    def run(self):
        logging.info("Starting sync run...")
        dest_index = self.target.build_index()
        all_source_uids: set[str] = set()

        for source, source_config in self.sources:
            logging.info(f"Processing source: {source_config.calendar.url}")
            source_events = source.fetch()

            for norm_event, source_event in source_events:
                # Generate our own UID based on a hash of the event's canonical data
                our_uid = str(norm_event.uid) + "@" + source_config.id + ".chronicle"
                all_source_uids.add(our_uid)

                # Apply rules to get the final event data that we want to represent in the destination calendar
                final_event = apply_rules(norm_event, source_config.ruleset)

                # Set our own UID in both the normalized event and the raw iCal component
                final_event.uid = our_uid
                source_event["UID"] = our_uid

                # Hash the final event data to detect changes later
                final_hash = hash_event(final_event)

                # apply the final event data to the raw iCal component for updating/creating
                source_event["SUMMARY"] = final_event.summary
                source_event["DESCRIPTION"] = final_event.description
                # raw_ical["DTSTART"] = final_event.dtstart
                # raw_ical["DTEND"] = final_event.dtend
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
