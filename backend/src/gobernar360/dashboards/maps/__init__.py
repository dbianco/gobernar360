"""Maps dashboard: public geographic layers on the municipality's map, and saved views.

The layers come from IDECOR (`catalogue`); only the properties each one lists are kept.
"""

from fastapi import APIRouter

from gobernar360.dashboards.maps import cache_router, layers_router, summary, views_router
from gobernar360.dashboards.maps.access import KEY
from gobernar360.dashboards.registry import DashboardModule

router = APIRouter()
router.include_router(layers_router.router)
router.include_router(cache_router.router)
router.include_router(views_router.router)

module = DashboardModule(
    key=KEY,
    name="Mapas",
    router=router,
    get_summary=summary.get_summary,
    indicators=(),
    # Nothing to judge month by month: a map has no status light and no report section.
    monthly=False,
)
