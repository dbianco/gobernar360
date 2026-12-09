"""Files somebody gave and never finished loading."""

from datetime import datetime, timedelta

from sqlalchemy import select

from gobernar360.platform.access import RequestContext
from gobernar360.platform.imports import jobs
from gobernar360.platform.imports.models import DRAFT, DataImport
from gobernar360.platform.tenant_crud import delete_entity

# They keep the whole file, which may be about people.
KEPT_FOR = timedelta(days=30)


def purge_drafts(ctx: RequestContext, now: datetime) -> int:
    """Delete the municipality's drafts nobody touched for 30 days; how many they were."""
    forgotten = [
        record
        for record in ctx.db.scalars(
            select(DataImport).where(
                DataImport.status == DRAFT, DataImport.updated_at < now - KEPT_FOR
            )
        )
        if not jobs.is_running(ctx.db, record.id)
    ]
    for record in forgotten:
        delete_entity(ctx, record)
    return len(forgotten)
