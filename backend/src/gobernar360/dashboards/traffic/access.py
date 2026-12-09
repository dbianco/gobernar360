"""Access dependencies of the traffic dashboard."""

from typing import Annotated

from fastapi import Depends

from gobernar360.platform.access import (
    AccessLevel,
    RequestContext,
    effective_level,
    require_dashboard,
)

KEY = "traffic"

Viewer = Annotated[RequestContext, Depends(require_dashboard(KEY, AccessLevel.VIEWER))]
Editor = Annotated[RequestContext, Depends(require_dashboard(KEY, AccessLevel.EDITOR))]
Admin = Annotated[RequestContext, Depends(require_dashboard(KEY, AccessLevel.ADMIN))]

# The least level that learns where one incident was and what was written about it. In a small
# town the corner and the day are enough to know who it was.
INCIDENT_DETAIL = AccessLevel.EDITOR


def sees_detail(ctx: RequestContext) -> bool:
    """Whether the member may know the place and the circumstances of one incident."""
    return effective_level(ctx.db, ctx.membership, KEY) >= INCIDENT_DETAIL
