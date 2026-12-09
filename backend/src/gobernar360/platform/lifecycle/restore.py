"""Bring a municipality in from an archive, here or in another installation."""

import hashlib
import json
import re
import uuid
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from itertools import batched
from pathlib import Path
from typing import Any

from sqlalchemy import Table, select, text
from sqlalchemy.orm import Session

from gobernar360.core.db import set_tenant
from gobernar360.platform import publication
from gobernar360.platform.access import system_context
from gobernar360.platform.lifecycle.export import FORMAT, MANIFEST, USERS, VERSION, file_of
from gobernar360.platform.lifecycle.tables import exported_tables, points_at_itself
from gobernar360.platform.models import Municipality, User

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
BATCH = 500


class ArchiveError(Exception):
    """The archive cannot be restored; nothing was changed."""


@dataclass
class RestoreReport:
    municipality: Municipality
    rows: int = 0
    # Emails of the accounts that did not exist here.
    new_accounts: list[str] = field(default_factory=list)
    # From each identifier of the archive to its new one.
    ids: dict[str, str] = field(default_factory=dict)


def _lines(archive: zipfile.ZipFile, name: str) -> Iterator[str]:
    with archive.open(name) as file:
        for line in file:
            yield line.decode().rstrip("\n")


def _read_manifest(archive: zipfile.ZipFile) -> dict[str, Any]:
    try:
        manifest = json.loads(archive.read(MANIFEST))
    except (KeyError, ValueError):
        raise ArchiveError("It is not an archive of a municipality: it has no manifest.") from None
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise ArchiveError("It is not an archive of a municipality.")
    if manifest.get("version") != VERSION:
        raise ArchiveError(
            f"The archive has version {manifest.get('version')} of the format; "
            f"this installation reads version {VERSION}."
        )
    return manifest


def _check_files(archive: zipfile.ZipFile, manifest: dict[str, Any]) -> None:
    """Every file has what the manifest says, before a single row is written."""
    for entry in [*manifest["tables"], manifest["users"]]:
        digest, rows = hashlib.sha256(), 0
        try:
            with archive.open(entry["file"]) as file:
                for line in file:
                    digest.update(line)
                    rows += 1
        except (KeyError, zipfile.BadZipFile):
            raise ArchiveError(f"{entry['file']} is missing or damaged.") from None
        if digest.hexdigest() != entry["sha256"] or rows != entry["rows"]:
            raise ArchiveError(f"{entry['file']} is not what the manifest says: it was changed.")


def _check_schema(manifest: dict[str, Any]) -> None:
    """The archive's tables are as this version has them. A table it lacks stays empty."""
    here = {table.name: {column.name for column in table.columns} for table in exported_tables()}
    differences = []
    for entry in manifest["tables"]:
        columns, expected = set(entry["columns"]), here.get(entry["name"])
        if expected is None:
            differences.append(f"{entry['name']} does not exist here")
        elif columns != expected:
            names = ", ".join(sorted(columns ^ expected))
            differences.append(f"{entry['name']} has other columns ({names})")
    if differences:
        raise ArchiveError(
            "The archive is of another version of gobernar360: "
            f"{'; '.join(differences)}. Restore it in an installation of the version it was "
            "exported from, upgrade that one and export it again."
        )


def _new_ids(archive: zipfile.ZipFile, manifest: dict[str, Any]) -> dict[str, str]:
    """A new identifier for each row, in the order the old ones had: whatever is listed by
    identifier when all else is equal stays in its place."""
    old = sorted(
        {manifest["municipality"]["id"]}
        | {
            row["id"]
            for entry in manifest["tables"]
            if "id" in entry["columns"]
            for row in map(json.loads, _lines(archive, entry["file"]))
        }
    )
    return dict(zip(old, sorted(str(uuid.uuid4()) for _ in old), strict=True))


def _restore_accounts(db: Session, archive: zipfile.ZipFile, report: RestoreReport) -> None:
    """Accounts are found by email. One that does not exist is made without a password, so
    nobody can use it until its owner is invited."""
    for row in map(json.loads, _lines(archive, USERS)):
        user = db.scalar(select(User).where(User.email == row["email"]))
        if user is None:
            user = User(email=row["email"], full_name=row["full_name"])
            db.add(user)
            db.flush()
            report.new_accounts.append(user.email)
        report.ids[row["id"]] = str(user.id)


def _insert(db: Session, table: Table, rows: list[str], slug: str | None) -> None:
    """`slug` takes the place of the address its public page had, which may still be in use."""
    columns = [column.name for column in table.columns]
    values = ", ".join(
        "COALESCE(:slug, slug)" if name == "slug" else f'"{name}"' for name in columns
    )
    names = ", ".join(f'"{name}"' for name in columns)
    params: dict[str, str | None] = {"rows": f"[{','.join(rows)}]"}
    if "slug" in columns:
        params["slug"] = slug
    db.execute(
        text(
            f'INSERT INTO "{table.name}" ({names}) SELECT {values} '
            f'FROM jsonb_populate_recordset(NULL::"{table.name}", CAST(:rows AS jsonb))'
        ),
        params,
    )


def restore_archive(
    db: Session, path: Path, today: date, slug: str | None = None, name: str | None = None
) -> RestoreReport:
    """Every row of the archive as a new municipality, in the transaction of `db`, which has
    no municipality yet. Raises `ArchiveError` if it cannot be; the caller undoes it all."""
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise ArchiveError("It is not an archive of a municipality.") from None
    with archive:
        manifest = _read_manifest(archive)
        _check_files(archive, manifest)
        _check_schema(manifest)
        told = manifest["municipality"]
        slug = slug or told["slug"]
        if SLUG.fullmatch(slug) is None:
            raise ArchiveError(
                f"{slug!r} is not a slug: use lowercase letters, digits and hyphens."
            )
        if db.scalar(select(Municipality.id).where(Municipality.slug == slug)):
            raise ArchiveError(f"There already is a municipality {slug!r}: choose another slug.")

        ids = _new_ids(archive, manifest)
        municipality = Municipality(
            id=uuid.UUID(ids[told["id"]]),
            name=name or told["name"],
            slug=slug,
            kind=told["kind"],
            created_at=datetime.fromisoformat(told["created_at"]),
        )
        report = RestoreReport(municipality, ids=ids)
        db.add(municipality)
        db.flush()
        set_tenant(db, municipality.id)
        _restore_accounts(db, archive, report)

        # Wherever one is written: in a reference, in a link without a foreign key, inside a
        # JSON document or in a path. What points at something already deleted stays as it is.
        def renamed(row: str) -> str:
            return _UUID.sub(lambda found: ids.get(found.group(), found.group()), row)

        present = {entry["name"] for entry in manifest["tables"]}
        for table in exported_tables():
            if table.name not in present:
                continue
            rows = map(renamed, _lines(archive, file_of(table.name)))
            # Rows that point at others of their table have to come together.
            groups = [tuple(rows)] if points_at_itself(table) else batched(rows, BATCH)
            for group in groups:
                if group:
                    _insert(db, table, list(group), slug if slug != told["slug"] else None)
                    report.rows += len(group)
        publication.refresh_site(system_context(db, municipality.id), today)
    return report
