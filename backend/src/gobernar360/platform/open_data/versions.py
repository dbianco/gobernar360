"""The versions of a dataset: when one is made, and what is told of it to the public.

A version is made when what is about to be shown is not what the last one showed, whatever
the reason: somebody uploaded a file or corrected a name, a month was closed, the page hides
counts from another number. It carries the name of whoever did it, or none when the platform
did it by itself.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from gobernar360.platform.access import RequestContext
from gobernar360.platform.audit import apply_audit_fields, record_change
from gobernar360.platform.open_data.models import DatasetVersion, OpenDataset

if TYPE_CHECKING:
    from gobernar360.platform.open_data.catalogue import Prepared

# What a dataset says of itself, besides its columns and when its data changed.
TEXT_FIELDS = ("title", "description", "source", "themes", "keywords", "periodicity")


def details(prepared: "Prepared") -> dict[str, Any]:
    """What a dataset says of itself."""
    definition = prepared.definition
    said = {name: getattr(definition, name) for name in TEXT_FIELDS}
    return said | {
        "themes": list(definition.themes),
        "keywords": list(definition.keywords),
        "columns": {column.name: [column.description, column.units] for column in prepared.columns},
        "label": prepared.label,
        "parts": prepared.parts,
    }


def _changes(
    last: DatasetVersion | None, said: dict[str, Any], prepared: "Prepared", modified: datetime
) -> dict[str, Any]:
    """What is different from the last version: whether the data is, which of the details are,
    and how many rows and which columns there were and there are."""
    if last is None:
        return {
            "data": True,
            "fields": [],
            "rows_before": None,
            "columns_added": [],
            "columns_removed": [],
            **_parts({}, {}),
        }
    data = last.content_hash != prepared.content_hash
    before, now = last.details["columns"], said["columns"]
    fields = [name for name in TEXT_FIELDS if last.details[name] != said[name]]
    if any(before[name] != now[name] for name in before.keys() & now.keys()):
        fields.append("columns")
    if not data and last.data_modified_at != modified:
        fields.append("updated")
    return {
        "data": data,
        "fields": fields,
        "rows_before": last.rows,
        "columns_added": [name for name in now if name not in before],
        "columns_removed": [name for name in before if name not in now],
        **_parts(last.details.get("parts", {}), said["parts"]),
    }


def _parts(before: dict[str, str], now: dict[str, str]) -> dict[str, list[str]]:
    """Of the parts a dataset is made of, if it is (the scale of each month, the ordinance of
    each year): which came, which were corrected and which are gone."""
    return {
        "parts_added": [label for label in now if label not in before],
        "parts_changed": [label for label in now if before.get(label, now[label]) != now[label]],
        "parts_removed": [label for label in before if label not in now],
    }


def of(ctx: RequestContext, row: OpenDataset) -> list[DatasetVersion]:
    """Every version of a dataset, the last one first."""
    return list(
        ctx.db.scalars(
            select(DatasetVersion)
            .where(DatasetVersion.dataset_id == row.id)
            .order_by(DatasetVersion.number.desc())
        )
    )


def sign(ctx: RequestContext, row: OpenDataset, changes: dict[str, Any], note: str = "") -> None:
    """Leave who changed a dataset for its next version, and in the audit log."""
    row.pending_author, row.pending_note = ctx.user.full_name, note or row.pending_note
    apply_audit_fields(ctx, row, creating=False)
    ctx.db.flush()
    record_change(ctx, "update", row, changes)


def _data_modified(
    row: OpenDataset, last: DatasetVersion | None, prepared: "Prepared", now: datetime
) -> datetime:
    """When the data last changed. Of an uploaded file, what was said with it. Of data the
    platform works out: the first time, what the data says; later, the moment a different
    content was seen, so whoever comes looking for changes does not miss one."""
    if row.content is None:
        if last is None:
            known = prepared.modified or now
        elif last.content_hash != prepared.content_hash:
            return now
        else:
            known = last.data_modified_at
    else:
        known = now
    return min(row.data_modified_at or known, now)


def record(
    ctx: RequestContext,
    row: OpenDataset,
    prepared: "Prepared",
    kept: dict[str, Any] | None,
    by: str | None,
    now: datetime,
) -> list[DatasetVersion]:
    """The versions of a dataset that is about to be shown, with a new one if it changed.

    `by` did whatever led to showing it, for what nobody is known to have changed.
    """
    versions = of(ctx, row)
    last = versions[0] if versions else None
    row.data_modified_at = _data_modified(row, last, prepared, now)
    said = details(prepared)
    changes = _changes(last, said, prepared, row.data_modified_at)
    if changes["data"] or changes["fields"]:
        version = DatasetVersion(
            municipality_id=ctx.municipality_id,
            dataset_id=row.id,
            number=last.number + 1 if last else 1,
            published_at=now,
            author_name=row.pending_author or by,
            note=row.pending_note,
            details=said,
            changes=changes,
            data_modified_at=row.data_modified_at,
            content_hash=prepared.content_hash,
            rows=len(prepared.rows),
            content=kept,
        )
        ctx.db.add(version)
        versions.insert(0, version)
    row.pending_author, row.pending_note = None, ""
    ctx.db.flush()
    return versions
