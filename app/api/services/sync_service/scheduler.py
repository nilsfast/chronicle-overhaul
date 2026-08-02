import datetime
import logging
from api.services.sync_service.schedule_solver import SchedulingSolver
from api.services.sync_service.utils import datetime_to_schedule_time
from icalendar import Event
from uuid import uuid4
from api.schemas import Task
from api.services.sync_service.targets import CaldavTarget

DEFAULT_HORIZON_DAYS = 14
DEFAULT_WORK_START_HOUR = 9
DEFAULT_WORK_END_HOUR = 17

TZ_INFO = datetime.datetime.now().astimezone().tzinfo


def calc_schedule_start_end(horizon: datetime.timedelta):
    now = datetime.datetime.now(tz=TZ_INFO).replace(second=0, microsecond=0)
    minute = (now.minute // 15 + 1) * 15
    if minute == 60:
        schedule_start = (now + datetime.timedelta(hours=1)).replace(minute=0)
    else:
        schedule_start = now.replace(minute=minute)
    schedule_end = schedule_start + horizon
    return schedule_start, schedule_end


def merge_overlapping_events(events):
    if not events:
        return []

    # Sort events by start time
    events.sort(key=lambda x: x["start_min"])
    merged_events = [events[0]]

    for current in events[1:]:
        last_merged = merged_events[-1]
        if current["start_min"] <= last_merged["start_min"] + last_merged["duration"]:
            # Overlapping events, merge them
            last_merged["duration"] = max(
                last_merged["duration"],
                current["start_min"] + current["duration"] - last_merged["start_min"],
            )
        else:
            # No overlap, add to merged list
            merged_events.append(current)

    return merged_events


def update_schedule(
    target: CaldavTarget,
    tasks: list[Task],
    horizon_days: int = DEFAULT_HORIZON_DAYS,
    work_day: tuple[int, int] = (DEFAULT_WORK_START_HOUR, DEFAULT_WORK_END_HOUR),
):
    horizon = datetime.timedelta(days=horizon_days)
    schedule_start, schedule_end = calc_schedule_start_end(horizon)
    logging.info(
        f"Calculated schedule start: {schedule_start}, schedule end: {schedule_end}"
    )

    # clear the schedule by deleting all previously created events (identified by X-CHRONICLE-TASK)
    target.clear_task_events()

    # get all the events from the database that are between schedule start and schedule end
    events = target.get_events_between(schedule_start, schedule_end)

    for event in events:
        logging.info(
            f"Event: {event.component.get('summary')}, start: {event.component.get('dtstart').dt}, end: {event.component.get('dtend').dt}"
        )
        logging.info(
            datetime_to_schedule_time(event.component["dtstart"].dt, schedule_start)
        )

    # strip the events down to start and duration for the solver
    # TODO figure out what happens when we have an event that starts before the schedule start but ends after the schedule start, or an event that starts before the schedule end but ends after the schedule end
    solver_events = [
        {
            "start_min": datetime_to_schedule_time(
                event.component["dtstart"].dt, schedule_start
            ),
            "duration": datetime_to_schedule_time(
                event.component["dtend"].dt, schedule_start
            )
            - datetime_to_schedule_time(event.component["dtstart"].dt, schedule_start),
        }
        for event in events
    ]

    solver_events = merge_overlapping_events(solver_events)

    logging.info(solver_events)

    solver_tasks = tasks.copy()

    if not solver_tasks or len(solver_tasks) == 0:
        logging.info("No tasks to schedule, exiting")
        return

    for task in tasks:
        logging.info(
            f"Task: {task.title}, duration: {task.duration}, due_date: {task.due_date}, not_before: {task.not_before}"
        )
        if task.due_date:
            task.due_date = datetime_to_schedule_time(task.due_date, schedule_start)
        if task.not_before:
            task.not_before = datetime_to_schedule_time(task.not_before, schedule_start)

    horizon_duration_in_minutes = horizon_days * 24 * 60

    logging.info(horizon_duration_in_minutes)
    logging.info(schedule_start.hour * 60 + schedule_start.minute)

    solver = SchedulingSolver(
        horizon_duration=horizon_duration_in_minutes,
        schedule_start=schedule_start,
        work_day=work_day,
        schedule_offset=schedule_start.hour * 60 + schedule_start.minute,
    )

    logging.info("Starting solver")
    schedule = solver.solve(solver_tasks, solver_events)
    logging.info("Solver finished")

    if not schedule:
        logging.warning("No valid schedule found")
        return

    logging.info("Updating calendar with new schedule")

    for task_event in schedule:
        event = Event()
        event.add("summary", task_event.title)
        event.add("description", task_event.description or "")
        event.add("dtstart", task_event.start)
        event.add("dtend", task_event.end)
        event.add("uid", str(uuid4()))
        event.add("X-CHRONICLE-TASK", task_event.id)
        event.add("X-CHRONICLE", "True")

        target.create(event)

        logging.info(
            f"Created event for task: {task_event.title}, start: {task_event.start}, end: {task_event.end}"
        )
