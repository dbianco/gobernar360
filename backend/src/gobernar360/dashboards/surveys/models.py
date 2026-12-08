"""Tables of the surveys dashboard. All are tenant data protected by row-level security.

An answer is of nobody: what is kept of it is the day, and the zone if they wanted to say it. What
stops somebody from answering twice is in another table, tied to the survey and not to the answer.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from gobernar360.core.db import AuditMixin, Base, TenantMixin, not_exported, uuid_pk

DRAFT, OPEN, CLOSED = "draft", "open", "closed"
STATES = (DRAFT, OPEN, CLOSED)
# A rating goes from 1 (very bad) to 5 (very good); a choice is one of its options.
RATING, CHOICE = "rating", "choice"
KINDS = (RATING, CHOICE)
MAX_RATING = 5
# From this one up somebody is satisfied.
SATISFIED_FROM = 4
# What a rating can be about, to follow it from one survey to the next: each is an indicator.
TOPICS = (
    "general",
    "cleaning",
    "lighting",
    "streets",
    "parks",
    "safety",
    "health",
    "attention",
)


def _fk(target: str) -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, ForeignKey(target, ondelete="CASCADE"), nullable=False, index=True)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class Survey(TenantMixin, AuditMixin, Base):
    """Some questions for the residents, through a link or the public page."""

    __tablename__ = "surveys_surveys"
    __table_args__ = (
        UniqueConstraint("municipality_id", "code"),
        CheckConstraint(_in("state", STATES), name="state_valid"),
        CheckConstraint("(state = 'draft') = (opened_at IS NULL)", name="opened_has_date"),
        CheckConstraint("(state = 'closed') = (closed_at IS NOT NULL)", name="closed_has_date"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # What its address ends with. Made up: who has not been given it does not find the survey.
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    intro: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    state: Mapped[str] = mapped_column(
        String(10), nullable=False, default=DRAFT, server_default=DRAFT
    )
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The last day it can be answered; null while nobody closes it.
    closes_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Whether the public page shows it, besides the link.
    is_listed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    # Whether it asks which zone of the map they live in.
    asks_zone: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    questions: Mapped[list["Question"]] = relationship(
        order_by="Question.position", cascade="all, delete-orphan", passive_deletes=True
    )

    def state_on(self, today: date) -> str:
        """One whose last day has passed is closed, though nobody closed it."""
        if self.state == OPEN and self.closes_on is not None and self.closes_on < today:
            return CLOSED
        return self.state


class Question(TenantMixin, AuditMixin, Base):
    __tablename__ = "surveys_questions"
    __table_args__ = (
        UniqueConstraint("survey_id", "position", deferrable=True, initially="DEFERRED"),
        CheckConstraint(_in("kind", KINDS), name="kind_valid"),
        CheckConstraint(f"topic IS NULL OR {_in('topic', TOPICS)}", name="topic_valid"),
        CheckConstraint("topic IS NULL OR kind = 'rating'", name="only_ratings_have_topic"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    survey_id: Mapped[uuid.UUID] = _fk("surveys_surveys.id")
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    text: Mapped[str] = mapped_column(String(300), nullable=False)
    topic: Mapped[str | None] = mapped_column(String(20), nullable=True)

    options: Mapped[list["Option"]] = relationship(
        order_by="Option.position", cascade="all, delete-orphan", passive_deletes=True
    )


class Option(TenantMixin, AuditMixin, Base):
    """One of the answers of a choice."""

    __tablename__ = "surveys_options"
    __table_args__ = (
        UniqueConstraint("question_id", "position", deferrable=True, initially="DEFERRED"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    question_id: Mapped[uuid.UUID] = _fk("surveys_questions.id")
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(String(200), nullable=False)


class SurveyResponse(TenantMixin, Base):
    """What somebody answered. It has no author, no hour and no address on purpose."""

    __tablename__ = "surveys_responses"
    __table_args__ = (Index("ix_surveys_responses_day", "municipality_id", "answered_on"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    survey_id: Mapped[uuid.UUID] = _fk("surveys_surveys.id")
    answered_on: Mapped[date] = mapped_column(Date, nullable=False)
    # Of the map. Null when it was not asked, or they did not say.
    zone_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("zones.id", ondelete="SET NULL"), nullable=True, index=True
    )


class Answer(TenantMixin, Base):
    __tablename__ = "surveys_answers"
    __table_args__ = (
        UniqueConstraint("response_id", "question_id"),
        CheckConstraint(f"rating BETWEEN 1 AND {MAX_RATING}", name="rating_valid"),
        CheckConstraint("(rating IS NULL) <> (option_id IS NULL)", name="rating_or_option"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    response_id: Mapped[uuid.UUID] = _fk("surveys_responses.id")
    question_id: Mapped[uuid.UUID] = _fk("surveys_questions.id")
    rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    option_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("surveys_options.id", ondelete="CASCADE"), nullable=True, index=True
    )


class SurveyDevice(TenantMixin, Base):
    """That a survey was already answered from a browser: a number the browser made up, hashed
    with the survey. It does not say what was answered, nor is it the same in another survey."""

    __tablename__ = "surveys_devices"
    __table_args__ = (
        UniqueConstraint("survey_id", "device_hash"),
        not_exported("only stops a browser from answering twice"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    survey_id: Mapped[uuid.UUID] = _fk("surveys_surveys.id")
    device_hash: Mapped[str] = mapped_column(String(64), nullable=False)
