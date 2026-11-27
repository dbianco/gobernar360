"""Maps dashboard: public geographic layers on the municipality's map, and saved views.

The layers come from IDECOR (`catalogue`); only the properties each one lists are kept.
"""

from fastapi import APIRouter

from gobernar360.dashboards.maps import summary
from gobernar360.dashboards.maps.access import KEY
from gobernar360.dashboards.registry import DashboardModule

router = APIRouter()

module = DashboardModule(
    key=KEY,
    name="Mapas",
    router=router,
    get_summary=summary.get_summary,
    indicators=(),
)
