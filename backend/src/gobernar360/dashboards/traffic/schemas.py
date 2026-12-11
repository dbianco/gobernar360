"""Request and response shapes of the traffic dashboard."""

import datetime as dt
import uuid
from typing import Annotated, ClassVar, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from gobernar360.dashboards.traffic.models import VEHICLES
from gobernar360.platform.api_types import Name, OrmModel, PatchModel, Year
from gobernar360.platform.usage import UsesMixin

Kind = Literal["collision", "run_over", "fall", "other"]
Vehicle = Literal["car", "motorcycle", "bicycle", "pickup", "truck", "bus", "farm", "other"]
# The worst that happened to anybody in it.
Severity = Literal["fatal", "injured", "damage"]
Band = Literal["dawn", "morning", "afternoon", "night", "unknown"]
Time = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
People = Annotated[int, Field(ge=0, le=999)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
# Each kind once, in the order of the list.
Vehicles = Annotated[
    list[Vehicle],
    AfterValidator(lambda chosen: [kind for kind in VEHICLES if kind in chosen]),
]
Month = Annotated[int, Field(ge=1, le=12)]
Count = Annotated[int, Field(ge=0, le=1_000_000)]


class IncidentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date
    time: Time | None = None
    kind: Kind
    injured: People = 0
    killed: People = 0
    vehicles: Vehicles = Field(default_factory=list)
    address: Address = ""
    circumstances: Text = ""


class IncidentPatch(PatchModel):
    model_config = ConfigDict(extra="forbid")
    nullable: ClassVar[frozenset[str]] = frozenset({"time"})

    date: dt.date | None = None
    time: Time | None = None
    kind: Kind | None = None
    injured: People | None = None
    killed: People | None = None
    vehicles: Vehicles | None = None
    address: Address | None = None
    circumstances: Text | None = None


class ZoneRef(OrmModel):
    id: uuid.UUID
    name: str


class IncidentOut(BaseModel):
    id: uuid.UUID
    date: dt.date
    time: str | None
    kind: str
    severity: Severity
    injured: int
    killed: int
    vehicles: list[str]
    # None for whoever may not know where it was nor what was written about it.
    address: str | None
    zones: list[ZoneRef] | None
    circumstances: str | None


class InfractionIn(BaseModel):
    name: Name


class InfractionOut(OrmModel):
    id: uuid.UUID
    name: str


class InfractionWithUses(InfractionOut, UsesMixin):
    """As listed in a parameters page: with how many records use it."""


class FineCountIn(BaseModel):
    infraction_id: uuid.UUID
    year: Year
    month: Month
    # None clears the month.
    count: Count | None


class FineCountOut(OrmModel):
    infraction_id: uuid.UUID
    year: int
    month: int
    count: int


class Toll(BaseModel):
    """Incidents, and the people hurt and killed in them."""

    incidents: int
    injured: int
    killed: int


class KindRow(Toll):
    kind: str


class VehicleRow(BaseModel):
    vehicle: str
    incidents: int


class BandRow(BaseModel):
    band: Band
    incidents: int


class MonthRow(BaseModel):
    month: int
    incidents: int
    # The same month of the year before.
    incidents_before: int
    # None: nobody loaded that month.
    fines: int | None


class InfractionRow(BaseModel):
    infraction: str
    fines: int


class SummaryOut(BaseModel):
    year: int
    # Up to which day it is compared with the year before.
    compared_to: dt.date
    totals: Toll
    before: Toll
    by_kind: list[KindRow]
    by_vehicle: list[VehicleRow]
    by_band: list[BandRow]
    monthly: list[MonthRow]
    fines: int
    by_infraction: list[InfractionRow]
