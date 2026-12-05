"""Downloads: the processes as a CSV and as open contracting data."""

import json
import uuid
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Response

from gobernar360.core.config import get_settings
from gobernar360.core.errors import not_found
from gobernar360.dashboards.procurement import ocds
from gobernar360.dashboards.procurement.access import KEY, Viewer
from gobernar360.dashboards.procurement.models import Tender
from gobernar360.dashboards.procurement.open_data import buyer_of, releases
from gobernar360.dashboards.procurement.processes import rows_out
from gobernar360.dashboards.procurement.schemas import Category, Method, TenderStatus
from gobernar360.dashboards.procurement.tenders_router import query_tenders
from gobernar360.platform.clock import Now
from gobernar360.platform.csv_export import csv_response, safe_text
from gobernar360.platform.listing import SearchText
from gobernar360.platform.tenant_crud import get_or_404

router = APIRouter()

COLUMNS = (
    "number",
    "year",
    "reference",
    "title",
    "status",
    "method",
    "method_details",
    "category",
    "currency",
    "value",
    "closes_on",
    "awarded",
    "suppliers",
    "ocid",
)


def _json(filename: str, data: dict[str, Any]) -> Response:
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/tenders.csv")
def export_tenders(
    ctx: Viewer,
    now: Now,
    q: SearchText = None,
    year: int | None = None,
    status: TenderStatus | None = None,
    method: Method | None = None,
    category: Category | None = None,
) -> Response:
    """The processes of the list, with what it shows of them to this reader."""
    tenders = ctx.db.scalars(query_tenders(q, year, status, method, category)).all()
    slug = buyer_of(ctx).slug

    def rows() -> Iterator[list[Any]]:
        for row in rows_out(ctx, tenders, now):
            told = row.model_dump(mode="json")
            names = "; ".join(party.name for party in row.suppliers if party.name)
            yield [
                *(
                    safe_text(told[name])
                    if name in ("reference", "title", "method_details")
                    else told[name]
                    for name in COLUMNS[:-2]
                ),
                safe_text(names),
                ocds.ocid(slug, row.number),
            ]

    return csv_response("purchases.csv", COLUMNS, rows())


@router.get("/export/releases.json")
def export_releases(ctx: Viewer, year: int | None = None) -> Response:
    """The processes of a year, or all of them, as an OCDS release package."""
    tenders = ctx.db.scalars(query_tenders(year=year)).all()
    if not tenders:
        # The standard has no empty package.
        raise not_found("There is nothing to export.")
    buyer = buyer_of(ctx)
    query = f"?year={year}" if year else ""
    uri = get_settings().app_link(f"/api/dashboards/{KEY}/export/releases.json{query}")
    name = f"ocds-{buyer.slug}{f'-{year}' if year else ''}.json"
    return _json(name, ocds.package(releases(ctx, tenders), buyer, uri))


@router.get("/tenders/{tender_id}/release.json")
def export_release(tender_id: uuid.UUID, ctx: Viewer) -> Response:
    """One process as an OCDS release."""
    [release] = releases(ctx, [get_or_404(ctx, Tender, tender_id)])
    return _json(f"{release['ocid']}.json", release)
