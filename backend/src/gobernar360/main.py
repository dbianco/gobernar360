"""Application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from gobernar360.core import logs
from gobernar360.core.config import Settings, get_settings
from gobernar360.core.errors import error_response, install_error_handlers
from gobernar360.dashboards import (
    budget,
    cabinet,
    communication,
    complaints,
    economic,
    environment,
    jobs,
    maps,
    procedures,
    procurement,
    projects,
    registry,
    social,
    surveys,
    traffic,
)
from gobernar360.operations import checks
from gobernar360.platform import (
    admin_router,
    auth_router,
    cidi_router,
    commitments_router,
    directory,
    field_router,
    indicators_router,
    notifications_router,
    operator_router,
    overview_router,
    public_router,
    publication_router,
    reports_router,
    residents_router,
    settings_router,
    sso_router,
    status_router,
    subjects_router,
)
from gobernar360.platform.ai import router as ai_router
from gobernar360.platform.ai import settings_router as ai_settings_router
from gobernar360.platform.cidi import fake_identity
from gobernar360.platform.geo import (
    background_router,
    profile_router,
    records_router,
    reference_router,
    zones_router,
)
from gobernar360.platform.imports import router as imports_router
from gobernar360.platform.open_data import router as open_data_router
from gobernar360.platform.transparency import router as transparency_router

CSRF_HEADER = "x-requested-with"
CSRF_HEADER_VALUE = "gobernar360"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def register_dashboards() -> None:
    """Install every dashboard module. Also used by commands that run outside the API."""
    for module in (
        projects.module,
        environment.module,
        economic.module,
        social.module,
        procedures.module,
        complaints.module,
        cabinet.module,
        maps.module,
        budget.module,
        procurement.module,
        surveys.module,
        traffic.module,
        jobs.module,
        communication.module,
    ):
        registry.register(module)


def check_production(settings: Settings) -> None:
    """Refuse to serve people with what is only for development: passwords that are in the
    repository, a CiDi that tells employees notices were handed over and hands over none, or
    an IDECOR that answers with saved samples."""
    if not settings.is_production:
        return
    if settings.cidi_mode == "fake":
        raise RuntimeError(
            "GOBERNAR360_CIDI_MODE is fake: residents would be told nothing, and anybody could "
            "sign in as anybody."
        )
    if settings.idecor_mode == "fake":
        raise RuntimeError(
            "GOBERNAR360_IDECOR_MODE is fake: the maps would show saved samples, not IDECOR."
        )
    if settings.ai_mode == "fake":
        raise RuntimeError(
            "GOBERNAR360_AI_MODE is fake: the assistant would answer with canned text, not a model."
        )
    known = settings.known_passwords()
    if known:
        raise RuntimeError(
            f"{' and '.join(known)} still use the password of the development database. Change "
            "it (ALTER ROLE ... PASSWORD ...) before serving anybody."
        )


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Before the first request, and not while the app is only being built (by a command)."""
    settings = get_settings()
    if settings.is_production:
        checks.check_roles()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    check_production(settings)
    app = FastAPI(
        title="gobernar360",
        # Its page comes from another site, which the security policy does not allow.
        docs_url=None if settings.is_production else "/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=_lifespan,
    )
    install_error_handlers(app)

    @app.middleware("http")
    async def require_csrf_header(request: Request, call_next):
        # Browsers cannot add a custom header to a cross-site form post, so requiring
        # one on unsafe methods blocks cross-site request forgery with cookie sessions.
        if (
            request.method not in SAFE_METHODS
            and request.url.path.startswith("/api")
            and request.headers.get(CSRF_HEADER) != CSRF_HEADER_VALUE
        ):
            return error_response(
                403, "csrf_header_missing", "The X-Requested-With header is required."
            )
        return await call_next(request)

    @app.middleware("http")
    async def protect_answers(request: Request, call_next):
        response = await call_next(request)
        # What the API answers is of whoever asked: neither guessed to be something else nor
        # kept by what is in the middle. The public files say how they may be kept.
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    app.middleware("http")(logs.log_request)

    # Added last so it wraps every response, including the CSRF rejection.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api = APIRouter(prefix="/api")

    @api.get("/health")
    def health() -> dict[str, str]:
        """The process is up. It says nothing of the database: restarting does not mend it."""
        return {"status": "ok"}

    @api.get("/health/ready", responses={503: {"description": "It cannot answer requests"}})
    def ready(response: Response) -> dict[str, str]:
        """Whether requests can be answered: the database is there and is migrated."""
        state = checks.readiness()
        if state != checks.READY:
            response.status_code = 503
        return {"status": state}

    register_dashboards()

    api.include_router(auth_router.router)
    api.include_router(sso_router.router)
    api.include_router(cidi_router.router)
    api.include_router(residents_router.router)
    # Only answers when the installation says so, which none in production may.
    api.include_router(fake_identity.router)
    api.include_router(notifications_router.router)
    api.include_router(operator_router.router)
    api.include_router(admin_router.router)
    api.include_router(settings_router.router)
    api.include_router(ai_settings_router.router)
    api.include_router(ai_router.router)
    api.include_router(overview_router.router)
    api.include_router(status_router.router)
    api.include_router(indicators_router.router)
    api.include_router(reports_router.router)
    api.include_router(publication_router.router)
    api.include_router(open_data_router.router)
    api.include_router(transparency_router.router)
    # Reads only the published copies, as a role that can read nothing else.
    api.include_router(public_router.router)
    api.include_router(subjects_router.router)
    api.include_router(directory.router)
    api.include_router(commitments_router.router)
    api.include_router(field_router.router)
    api.include_router(imports_router.router)
    api.include_router(zones_router.router)
    api.include_router(background_router.router)
    api.include_router(profile_router.router)
    api.include_router(records_router.router)
    api.include_router(reference_router.router)
    for module in registry.all_modules():
        api.include_router(module.router, prefix=f"/dashboards/{module.key}", tags=[module.key])
        if module.public_router is not None:
            api.include_router(
                module.public_router, prefix=f"/public/{{slug}}/{module.key}", tags=["public"]
            )
        if module.resident_router is not None:
            api.include_router(
                module.resident_router, prefix=f"/resident/{{slug}}/{module.key}", tags=["resident"]
            )
    app.include_router(api)
    return app
