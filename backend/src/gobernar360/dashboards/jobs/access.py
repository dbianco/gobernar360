"""Access dependencies of the jobs dashboard."""

from typing import Annotated

from fastapi import Depends

from gobernar360.platform.access import AccessLevel, RequestContext, require_dashboard

KEY = "jobs"

# Offers and counts.
Viewer = Annotated[RequestContext, Depends(require_dashboard(KEY, AccessLevel.VIEWER))]
# Whoever is looking for a job is known only from here up.
Editor = Annotated[RequestContext, Depends(require_dashboard(KEY, AccessLevel.EDITOR))]
Admin = Annotated[RequestContext, Depends(require_dashboard(KEY, AccessLevel.ADMIN))]
