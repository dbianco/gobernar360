"""Platform operator: municipalities, their enabled dashboards and their users."""

import uuid
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from gobernar360.core.db import set_tenant
from gobernar360.core.errors import conflict, not_found, validation_error
from gobernar360.dashboards import registry
from gobernar360.platform import accounts, members, publication, settings_router
from gobernar360.platform.access import (
    CurrentUser,
    Db,
    RequestContext,
    require_operator,
    system_context,
)
from gobernar360.platform.audit import record_change
from gobernar360.platform.clock import Now, Today
from gobernar360.platform.lifecycle import events
from gobernar360.platform.lifecycle.export import write_archive
from gobernar360.platform.lifecycle.models import DELETED, EXPORTED
from gobernar360.platform.lifecycle.remove import delete_municipality, last_export
from gobernar360.platform.models import Municipality, MunicipalityDashboard, User
from gobernar360.platform.schemas import MunicipalityOut, Password
from gobernar360.platform.settings_router import SettingsOut

router = APIRouter(prefix="/platform", tags=["platform"], dependencies=[Depends(require_operator)])


MunicipalityKind = Literal["municipality", "commune"]


class MunicipalityIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=200)]
    slug: Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=100)]
    kind: MunicipalityKind


class SuspensionOut(BaseModel):
    at: datetime
    reason: str
    # Who suspended it; None if that account was deleted since.
    by: str | None


class MunicipalityDetail(MunicipalityOut):
    dashboards: list[str]
    # Set while the municipality is suspended.
    suspension: SuspensionOut | None
    # When its last archive was made; one after suspending it is needed to delete it.
    exported_at: datetime | None


class SuspensionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class DeletionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Its name, typed by the operator.
    name: Annotated[str, Field(max_length=200)]


class DashboardKeysIn(BaseModel):
    keys: list[str]


class MunicipalityPatch(BaseModel):
    """The slug identifies the municipality and cannot be changed."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] = (
        None
    )
    kind: MunicipalityKind = None


class GeographyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Six digits, as in IDECOR's layers, e.g. 360124.
    idecor_key: Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")] | None
    # Name of a CONAE layer. Only what is safe in an address: it becomes part of one.
    conae_layer: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9:_-]{1,100}$")] | None


class PasswordIn(BaseModel):
    password: Password


def _enabled_keys(db: Session, municipality_id: uuid.UUID) -> list[str]:
    return sorted(
        db.scalars(
            select(MunicipalityDashboard.dashboard_key).where(
                MunicipalityDashboard.municipality_id == municipality_id
            )
        )
    )


def _suspension(db: Session, municipality: Municipality) -> SuspensionOut | None:
    if not municipality.is_suspended:
        return None
    by = db.get(User, municipality.suspended_by) if municipality.suspended_by else None
    return SuspensionOut(
        at=municipality.suspended_at,
        reason=municipality.suspension_reason,
        by=by.full_name if by else None,
    )


def _detail(db: Session, municipality: Municipality) -> MunicipalityDetail:
    return MunicipalityDetail(
        **MunicipalityOut.model_validate(municipality).model_dump(),
        dashboards=_enabled_keys(db, municipality.id),
        suspension=_suspension(db, municipality),
        exported_at=last_export(db, municipality),
    )


def _get_municipality(db: Session, municipality_id: uuid.UUID) -> Municipality:
    municipality = db.get(Municipality, municipality_id)
    if municipality is None:
        raise not_found("Municipality not found.")
    return municipality


@router.get("/municipalities")
def list_municipalities(db: Db) -> list[MunicipalityDetail]:
    municipalities = db.scalars(select(Municipality).order_by(Municipality.name))
    return [_detail(db, municipality) for municipality in municipalities]


@router.post("/municipalities", status_code=201)
def create_municipality(payload: MunicipalityIn, db: Db) -> MunicipalityDetail:
    if db.scalar(select(Municipality.id).where(Municipality.slug == payload.slug)):
        raise conflict("A municipality with this slug already exists.")
    municipality = Municipality(**payload.model_dump())
    db.add(municipality)
    db.flush()
    return _detail(db, municipality)


@router.get("/dashboards")
def list_registered_dashboards() -> list[str]:
    return sorted(module.key for module in registry.all_modules())


def _refresh_publication(db: Session, municipality_id: uuid.UUID, today: date) -> None:
    """Keep the public page in step: a disabled dashboard or an old name must not linger."""
    set_tenant(db, municipality_id)
    publication.refresh_site(system_context(db, municipality_id), today)


@router.put("/municipalities/{municipality_id}/dashboards")
def set_enabled_dashboards(
    municipality_id: uuid.UUID, payload: DashboardKeysIn, db: Db, today: Today
) -> MunicipalityDetail:
    municipality = _get_municipality(db, municipality_id)
    unknown = sorted(key for key in payload.keys if registry.get_module(key) is None)
    if unknown:
        raise validation_error(f"Unknown dashboards: {', '.join(unknown)}.")
    db.execute(
        delete(MunicipalityDashboard).where(
            MunicipalityDashboard.municipality_id == municipality_id
        )
    )
    db.add_all(
        MunicipalityDashboard(municipality_id=municipality_id, dashboard_key=key)
        for key in set(payload.keys)
    )
    db.flush()
    set_tenant(db, municipality_id)
    publication.forget_dashboards(system_context(db, municipality_id), keep=set(payload.keys))
    _refresh_publication(db, municipality_id, today)
    return _detail(db, municipality)


@router.patch("/municipalities/{municipality_id}")
def update_municipality(
    municipality_id: uuid.UUID, payload: MunicipalityPatch, db: Db, today: Today
) -> MunicipalityDetail:
    municipality = _get_municipality(db, municipality_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(municipality, field, value)
    db.flush()
    _refresh_publication(db, municipality_id, today)
    return _detail(db, municipality)


def get_operator_context(municipality_id: uuid.UUID, db: Db, user: CurrentUser) -> RequestContext:
    """The operator acting on the municipality named in the path, without being a member."""
    _get_municipality(db, municipality_id)
    # Scopes the transaction so the audit trail of the municipality can be written.
    set_tenant(db, municipality_id)
    return RequestContext(user=user, municipality_id=municipality_id, membership=None, db=db)


OperatorContext = Annotated[RequestContext, Depends(get_operator_context)]

router.include_router(
    members.build_router(get_operator_context),
    prefix="/municipalities/{municipality_id}",
)
# Everything a municipality's administrators configure, the operator can too.
router.include_router(
    settings_router.build_router(get_operator_context),
    prefix="/municipalities/{municipality_id}",
)


@router.put("/municipalities/{municipality_id}/settings/geography")
def set_geography(payload: GeographyIn, ctx: OperatorContext) -> SettingsOut:
    """Where the municipality is in the official services. Its own administrators see it and
    cannot change it: somebody else's key would bring in somebody else's town."""
    row = settings_router.own_row(ctx)
    row.idecor_key, row.conae_layer = payload.idecor_key, payload.conae_layer
    return settings_router.save_settings(ctx, row, payload.model_dump())


@router.put("/municipalities/{municipality_id}/users/{membership_id}/password", status_code=204)
def set_member_password(
    membership_id: uuid.UUID, payload: PasswordIn, ctx: OperatorContext
) -> None:
    """Only the operator may do this: accounts are shared between municipalities, so a
    municipality administrator could otherwise take over someone else's account."""
    membership = members.get_membership(ctx, membership_id)
    accounts.set_password(ctx.db, ctx.db.get(User, membership.user_id), payload.password)
    record_change(ctx, "update", membership, {"password": "changed"})
    ctx.db.flush()


@router.post("/municipalities/{municipality_id}/suspension", status_code=201)
def suspend_municipality(
    payload: SuspensionIn, ctx: OperatorContext, today: Today
) -> MunicipalityDetail:
    """Stop everyone from working in the municipality, keeping all its data.

    Members already signed in are refused from their next request on, and its public page
    goes dark.
    """
    municipality = _get_municipality(ctx.db, ctx.municipality_id)
    if municipality.is_suspended:
        raise conflict("The municipality is already suspended.")
    municipality.suspended_at = datetime.now(UTC)
    municipality.suspension_reason = payload.reason
    municipality.suspended_by = ctx.user.id
    ctx.db.flush()
    record_change(ctx, "update", municipality, {"suspended": True, "reason": payload.reason})
    publication.refresh_site(ctx, today)
    return _detail(ctx.db, municipality)


@router.delete("/municipalities/{municipality_id}/suspension")
def resume_municipality(ctx: OperatorContext, today: Today) -> MunicipalityDetail:
    """Let the municipality's members work again, exactly as before the suspension."""
    municipality = _get_municipality(ctx.db, ctx.municipality_id)
    if not municipality.is_suspended:
        raise conflict("The municipality is not suspended.")
    municipality.suspended_at = None
    municipality.suspension_reason = ""
    municipality.suspended_by = None
    ctx.db.flush()
    record_change(ctx, "update", municipality, {"suspended": False})
    publication.refresh_site(ctx, today)
    return _detail(ctx.db, municipality)


@router.post("/municipalities/{municipality_id}/export", response_class=FileResponse)
def export_municipality(ctx: OperatorContext, now: Now) -> FileResponse:
    """Everything the municipality has, in one file (docs/municipality-archive.md). It holds
    personal data: whoever makes it answers for it, and it is recorded."""
    municipality = _get_municipality(ctx.db, ctx.municipality_id)
    with NamedTemporaryFile(suffix=".zip", delete=False) as file:
        try:
            report = write_archive(municipality.id, file, now)
        except BaseException:
            Path(file.name).unlink()
            raise
    events.record(ctx.db, EXPORTED, municipality, ctx.user, asdict(report))
    return FileResponse(
        file.name,
        media_type="application/zip",
        filename=f"{municipality.slug}-{now:%Y-%m-%d}.zip",
        background=BackgroundTask(Path(file.name).unlink),
    )


@router.delete("/municipalities/{municipality_id}", status_code=204)
def remove_municipality(payload: DeletionIn, ctx: OperatorContext) -> None:
    """Delete it and everything it has. There is no way back but its archive."""
    municipality = _get_municipality(ctx.db, ctx.municipality_id)
    rows = delete_municipality(ctx.db, municipality, payload.name)
    events.record(ctx.db, DELETED, municipality, ctx.user, {"rows": rows})
