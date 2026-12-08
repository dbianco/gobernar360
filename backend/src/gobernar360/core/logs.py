"""What the application writes for whoever runs it: never data of people.

A request is logged by its route, `/api/dashboards/social/people/{person_id}`, not by its address:
identifiers, documents searched and network addresses stay out.
"""

import json
import logging
import sys
import time
from datetime import UTC, datetime

from fastapi import Request

access = logging.getLogger("gobernar360.access")
# Asked every few seconds by whatever watches the application.
QUIET = {"/api/health", "/api/health/ready"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "at": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            entry["error"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def configure(log_format: str) -> None:
    """Everything to the standard output, a line per message."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        JsonFormatter()
        if log_format == "json"
        else logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    # It writes each request with its whole address, and the HTTP client those it calls.
    for name in ("uvicorn.access", "httpx2", "httpcore2"):
        logging.getLogger(name).setLevel(logging.WARNING)


def _route(request: Request) -> str:
    """The address with the names of its parameters instead of their values."""
    if request.scope.get("route") is None:
        # It may be anything somebody typed.
        return "(no route)"
    names = {str(value): name for name, value in request.path_params.items()}
    return "/".join(
        f"{{{names[part]}}}" if part in names else part for part in request.url.path.split("/")
    )


async def log_request(request: Request, call_next):
    """Middleware: a line per request, with its route, its answer and how long it took."""
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = _route(request)
        if route not in QUIET:
            milliseconds = round((time.perf_counter() - started) * 1000)
            access.info(
                "%s %s %s %s ms",
                request.method,
                route,
                status,
                milliseconds,
                extra={
                    "fields": {
                        "method": request.method,
                        "route": route,
                        "status": status,
                        "ms": milliseconds,
                    }
                },
            )
