"""Access dependencies of the purchases dashboard."""

from typing import Annotated

from fastapi import Depends

from gobernar360.platform.access import (
    AccessLevel,
    RequestContext,
    effective_level,
    require_dashboard,
)

KEY = "procurement"

Viewer = Annotated[RequestContext, Depends(require_dashboard(KEY, AccessLevel.VIEWER))]
Editor = Annotated[RequestContext, Depends(require_dashboard(KEY, AccessLevel.EDITOR))]
Admin = Annotated[RequestContext, Depends(require_dashboard(KEY, AccessLevel.ADMIN))]


def sees_reserved(ctx: RequestContext) -> bool:
    """Whether the member reads what is not for everybody: internal notes at any time, and the
    offers and the proposed awards until there is an award."""
    return effective_level(ctx.db, ctx.membership, KEY) >= AccessLevel.EDITOR
