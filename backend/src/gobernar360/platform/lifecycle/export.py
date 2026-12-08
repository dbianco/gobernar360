"""A municipality as an archive: every row it has, with a manifest to check it by."""

import hashlib
import json
import uuid
import zipfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, BinaryIO

from sqlalchemy import Table, func, literal_column, select, text, union
from sqlalchemy.orm import Session

from gobernar360.core.db import get_engine, set_tenant
from gobernar360.platform.geo.types import Geometry
from gobernar360.platform.lifecycle.tables import belongs_to, exported_tables
from gobernar360.platform.models import Municipality, User

FORMAT = "gobernar360-municipality"
VERSION = 1
MANIFEST = "manifest.json"
USERS = "users.jsonl"


def file_of(table: str) -> str:
    return f"tables/{table}.jsonl"


@dataclass(frozen=True)
class ExportReport:
    rows: int
    tables: int
    users: int


@contextmanager
def _frozen_session(municipality_id: uuid.UUID) -> Iterator[Session]:
    """Reads everything as it was at one moment, whatever changes meanwhile."""
    engine = get_engine().execution_options(isolation_level="REPEATABLE READ")
    with Session(engine) as db, db.begin():
        db.execute(text("SET TRANSACTION READ ONLY"))
        set_tenant(db, municipality_id)
        yield db


def _rows(db: Session, table: Table, municipality_id: uuid.UUID) -> Iterator[str]:
    """Each row as the JSON text the database writes, never read as Python values on the
    way: amounts keep all their digits, and geometries all their bits."""
    inner = (
        select(
            *(
                # As GeoJSON, which is what JSON gets of it, it would be rounded.
                literal_column(f'"{table.name}"."{column.name}"::text').label(column.name)
                if isinstance(column.type, Geometry)
                else column
                for column in table.columns
            )
        )
        .where(belongs_to(table, municipality_id))
        .order_by(*table.primary_key.columns)
        .subquery("kept")
    )
    row = func.to_jsonb(literal_column("kept")).op("::")(literal_column("text"))
    query = select(row).select_from(inner).execution_options(yield_per=500)
    yield from db.scalars(query)


def _people_named(db: Session, municipality_id: uuid.UUID) -> list[User]:
    """The accounts the rows point at, members or not: who wrote what, who owes what."""
    named = [
        select(column).where(belongs_to(table, municipality_id), column.is_not(None))
        for table in exported_tables()
        for column in table.columns
        if any(key.column.table is User.__table__ for key in column.foreign_keys)
    ]
    return list(db.scalars(select(User).where(User.id.in_(union(*named))).order_by(User.email)))


def _write(archive: zipfile.ZipFile, name: str, lines: Iterable[str]) -> dict[str, Any]:
    digest, rows = hashlib.sha256(), 0
    with archive.open(name, "w", force_zip64=True) as file:
        for line in lines:
            encoded = f"{line}\n".encode()
            file.write(encoded)
            digest.update(encoded)
            rows += 1
    return {"file": name, "rows": rows, "sha256": digest.hexdigest()}


def write_archive(municipality_id: uuid.UUID, file: BinaryIO, now: datetime) -> ExportReport:
    """The whole municipality. Accounts go by email and name: never a password, a session, a
    link or a secret of its connections."""
    with (
        _frozen_session(municipality_id) as db,
        zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive,
    ):
        municipality = db.get_one(Municipality, municipality_id)
        tables = [
            {
                "name": table.name,
                "columns": sorted(column.name for column in table.columns),
                **_write(archive, file_of(table.name), _rows(db, table, municipality_id)),
            }
            for table in exported_tables()
        ]
        users = _write(
            archive,
            USERS,
            (
                json.dumps(
                    {"id": str(user.id), "email": user.email, "full_name": user.full_name},
                    ensure_ascii=False,
                )
                for user in _people_named(db, municipality_id)
            ),
        )
        manifest = {
            "format": FORMAT,
            "version": VERSION,
            "exported_at": now.isoformat(),
            "municipality": {
                "id": str(municipality.id),
                "name": municipality.name,
                "slug": municipality.slug,
                "kind": municipality.kind,
                "created_at": municipality.created_at.isoformat(),
            },
            "tables": tables,
            "users": users,
        }
        archive.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
    return ExportReport(
        rows=sum(table["rows"] for table in tables), tables=len(tables), users=users["rows"]
    )
