"""Large files are applied and undone after the request, with their progress to be seen.

The work is one transaction, so nobody sees any of it until it ends; how far it got goes in
others, short ones. If the process stops, the database takes the work back and the job is left
without signs of life: after a while it is taken as interrupted, and can be started again.
"""

import logging
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from gobernar360.core.db import tenant_session
from gobernar360.core.errors import ApiError, forbidden
from gobernar360.platform.access import RequestContext
from gobernar360.platform.imports import service
from gobernar360.platform.imports.models import DataImport, DataImportJob
from gobernar360.platform.models import Membership

logger = logging.getLogger(__name__)

APPLY, UNDO = "apply", "undo"
RUNNING, DONE, FAILED = "running", "done", "failed"
# Rows a request loads while the person waits: a couple of seconds.
LARGE = 2_000
# Checking the largest file takes less than this, and every batch written is a sign of life.
LOST_AFTER = timedelta(minutes=5)
INTERRUPTED = "import_interrupted"


def _now() -> datetime:
    return datetime.now(UTC)


def find(db: Session, import_id: uuid.UUID) -> DataImportJob | None:
    """The job of an import, if it ever had one; one that was lost says that it failed."""
    job = db.get(DataImportJob, import_id, populate_existing=True)
    if job is not None and job.state == RUNNING and job.updated_at < _now() - LOST_AFTER:
        job.state, job.error = FAILED, INTERRUPTED
    return job


def is_running(db: Session, import_id: uuid.UUID) -> bool:
    job = find(db, import_id)
    return job is not None and job.state == RUNNING


def start(ctx: RequestContext, record: DataImport, step: str, total: int) -> None:
    """Say that the work is about to begin, in the request's transaction."""
    job = ctx.db.get(DataImportJob, record.id)
    if job is None:
        job = DataImportJob(import_id=record.id, municipality_id=ctx.municipality_id)
        ctx.db.add(job)
    job.step, job.state, job.done, job.total, job.error = step, RUNNING, 0, total, None
    job.updated_at = _now()
    ctx.db.flush()


def _tell(municipality_id: uuid.UUID, import_id: uuid.UUID, **values: object) -> None:
    with tenant_session(municipality_id) as db:
        job = db.get(DataImportJob, import_id)
        # Whoever deleted the municipality meanwhile took the job with it.
        if job is not None:
            for name, value in values.items():
                setattr(job, name, value)
            job.updated_at = _now()


def _member_context(db: Session, municipality_id: uuid.UUID, user_id: uuid.UUID) -> RequestContext:
    """Whoever started it, with the permissions they have now."""
    membership = db.scalar(
        select(Membership).where(
            Membership.user_id == user_id, Membership.municipality_id == municipality_id
        )
    )
    if membership is None:
        raise forbidden("They no longer belong to the municipality.")
    return RequestContext(
        user=membership.user, municipality_id=municipality_id, membership=membership, db=db
    )


def run(
    municipality_id: uuid.UUID, user_id: uuid.UUID, import_id: uuid.UUID, step: str, today: date
) -> None:
    """The work itself, once the request that started it has committed."""

    def advance(done: int, total: int) -> None:
        _tell(municipality_id, import_id, done=min(done, total), total=total)

    try:
        with tenant_session(municipality_id) as db:
            ctx = _member_context(db, municipality_id, user_id)
            record, entity = service.load_locked(ctx, import_id)
            if step == APPLY:
                service.apply(ctx, record, entity, today, advance)
            else:
                service.undo(ctx, record, entity, advance)
    except ApiError as error:
        _tell(municipality_id, import_id, state=FAILED, error=error.code)
    except Exception:
        logger.exception("The import %s could not be finished (%s).", import_id, step)
        _tell(municipality_id, import_id, state=FAILED, error="generic")
    else:
        _tell(municipality_id, import_id, state=DONE)
