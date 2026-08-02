from dataclasses import dataclass
import datetime

from pydantic import BaseModel


@dataclass
class NormalizedEvent:
    uid: str
    summary: str
    description: str
    dtstart: datetime.datetime
    dtend: datetime.datetime


class Action(BaseModel):
    type: str
    field: dict


class Condition(BaseModel):
    field: str
    operator: str
    value: str


class Rule(BaseModel):
    enabled: bool
    conditions: list[Condition]
    actions: list[Action]
