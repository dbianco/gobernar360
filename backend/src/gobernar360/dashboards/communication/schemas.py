"""Request and response shapes of the communication dashboard."""

import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from gobernar360.dashboards.communication.models import FIGURES
from gobernar360.dashboards.communication.urls import normalise_url
from gobernar360.platform.api_types import Name, OrmModel
from gobernar360.platform.usage import UsesMixin

Network = Literal["instagram", "facebook", "x", "tiktok", "youtube", "other"]
AccountKind = Literal["municipality", "mayor"]
PostFormat = Literal["text", "photo", "video", "reel", "story", "other"]
Figure = Annotated[int, Field(ge=0, le=2_000_000_000)]
Summary = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class AccountIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    network: Network
    kind: AccountKind
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    active: bool = True


class AccountOut(OrmModel, UsesMixin):
    id: uuid.UUID
    network: Network
    kind: AccountKind
    label: str
    active: bool


class PostIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: uuid.UUID
    published_on: date
    url: str
    format: PostFormat
    summary: Summary = ""
    reach: Figure | None = None
    impressions: Figure | None = None
    likes: Figure | None = None
    comments: Figure | None = None
    shares: Figure | None = None
    saves: Figure | None = None
    link_clicks: Figure | None = None
    metrics_as_of: date | None = None

    @field_validator("url")
    @classmethod
    def _address(cls, value: str) -> str:
        return normalise_url(value)

    @model_validator(mode="after")
    def _figures_have_their_date(self) -> "PostIn":
        if self.metrics_as_of is None and any(getattr(self, name) is not None for name in FIGURES):
            raise ValueError("metrics_as_of is needed when a figure is given.")
        return self


class PostOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    account_label: str
    published_on: date
    url: str
    format: PostFormat
    summary: str
    reach: int | None
    impressions: int | None
    likes: int | None
    comments: int | None
    shares: int | None
    saves: int | None
    link_clicks: int | None
    metrics_as_of: date | None
    # Likes, comments, shares and saves; None when none was copied.
    interactions: int | None
    achievement_ids: list[uuid.UUID]


ShownState = Literal["told", "untold", "dismissed"]
SourceKind = Literal["project_finished", "target_met", "manual"]


class AchievementRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_kind: SourceKind
    ref: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class LinksIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    achievements: Annotated[list[AchievementRef], Field(max_length=50)]


class DismissIn(AchievementRef):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None


class ManualIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    occurred_on: date


class PostRef(BaseModel):
    id: uuid.UUID
    url: str
    account_label: str
    published_on: date


class AchievementOut(BaseModel):
    # None while it is only a candidate: nobody has acted on it.
    id: uuid.UUID | None
    source_kind: SourceKind
    ref: str
    title: str
    occurred_on: date
    dashboard_key: str | None
    state: ShownState
    dismissed_reason: str | None
    posts: list[PostRef]


class WeekRow(BaseModel):
    # The Monday the week starts on.
    week_start: date
    account_id: uuid.UUID
    posts: int


class AccountPulse(BaseModel):
    account_id: uuid.UUID
    label: str
    kind: AccountKind
    network: Network
    last_post_on: date | None
    days_since: int | None


class SummaryOut(BaseModel):
    year: int
    weekly: list[WeekRow]
    # Posts of each calendar month, January first.
    monthly: list[int]
    accounts: list[AccountPulse]


__all__ = ["AccountIn", "AccountOut", "Name", "PostIn", "PostOut", "SummaryOut"]
