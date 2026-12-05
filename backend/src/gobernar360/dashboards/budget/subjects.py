"""Expense lines as something other modules may point at: a project is charged to one."""

import uuid
from collections.abc import Collection

from sqlalchemy import Select, select

from gobernar360.dashboards.budget.models import EXPENSE, Budget, Line
from gobernar360.dashboards.registry import LinkableRecord, SubjectRecord
from gobernar360.platform.access import RequestContext
from gobernar360.platform.listing import every_word

LINE = "line"


def _records(ctx: RequestContext, query: Select) -> list[SubjectRecord]:
    """The year is part of the name: the same code is a different line every year."""
    return [
        SubjectRecord(
            id=line_id,
            label=f"{code} · {name} ({year})",
            path=f"/d/budget/lines/{line_id}",
            # The two columns that identify it in the budget's own open data.
            reference=f"{year}/{code}",
        )
        for line_id, code, name, year in ctx.db.execute(query)
    ]


_LINES = (
    select(Line.id, Line.code, Line.name, Budget.year)
    .join(Budget, Line.budget_id == Budget.id)
    .where(Line.kind == EXPENSE)
)


def _search(ctx: RequestContext, words: str, limit: int) -> list[SubjectRecord]:
    """Lines by code or name, those of the latest year first."""
    return _records(
        ctx,
        _LINES.where(*every_word(words, Line.code, Line.name))
        .order_by(Budget.year.desc(), Line.code)
        .limit(limit),
    )


def _describe(ctx: RequestContext, ids: Collection[uuid.UUID]) -> list[SubjectRecord]:
    return _records(ctx, _LINES.where(Line.id.in_(ids)))


LINKABLE = LinkableRecord(kind=LINE, search=_search, describe=_describe, funds=True)
