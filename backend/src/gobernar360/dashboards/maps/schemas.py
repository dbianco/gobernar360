"""What a saved view holds, and what the routes of views answer."""

import math
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

# Trimmed before its length is checked, so a name of spaces is empty.
ViewName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ViewState(BaseModel):
    """What a map shows. `version` lets a later shape be told apart from this one."""

    model_config = ConfigDict(extra="forbid")

    version: Literal[1]
    # A key of `platform/geo/backgrounds`; None for the default.
    background: str | None
    zone_ids: Annotated[list[uuid.UUID], Field(max_length=200)]
    layers: Annotated[list[str], Field(max_length=100)]
    # Latitude and longitude.
    center: tuple[float, float]
    zoom: Annotated[int, Field(ge=0, le=22)]

    @field_validator("center")
    @classmethod
    def _on_the_globe(cls, center: tuple[float, float]) -> tuple[float, float]:
        latitude, longitude = center
        if not (math.isfinite(latitude) and abs(latitude) <= 90):
            raise ValueError("The latitude is out of range.")
        if not (math.isfinite(longitude) and abs(longitude) <= 180):
            raise ValueError("The longitude is out of range.")
        return center


class ViewIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: ViewName
    shared: bool = False
    state: ViewState


class ViewPatch(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: ViewName | None = None
    shared: bool | None = None


class Skipped(BaseModel):
    """What the view pointed at that is no longer there, left out when it was opened."""

    zones: int = 0
    layers: int = 0
    background: bool = False


class ViewSummary(BaseModel):
    id: uuid.UUID
    name: str
    shared: bool
    owner_id: uuid.UUID
    owner_name: str
    # Whoever asks saved it.
    mine: bool
    created_at: datetime
    updated_at: datetime


class ViewOut(ViewSummary):
    state: ViewState
    skipped: Skipped
