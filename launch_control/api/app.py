"""The FastAPI application: request guard, error handlers and the routers."""

import sqlite3, uuid, re, time
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException


from launch_control.errors import ApiError, MAX_BODY, error_response
from launch_control.logs import log
from launch_control.services.backups import start_daily_backup, wait_for_daily_backup
from launch_control.services.session import same_secret
from launch_control import __version__, state


from launch_control.api import backups as _backups
from launch_control.api import system as _system
from launch_control.api import projects as _projects
from launch_control.api import tasks as _tasks
from launch_control.api import gates as _gates
from launch_control.api import imports as _imports
from launch_control.api import plan as _plan
from launch_control.api import events as _events
from launch_control.api import recurrences as _recurrences
from launch_control.api import release as _release
from launch_control.api import release_checks as _release_checks
from launch_control.api import budget as _budget
from launch_control.api import assets as _assets
from launch_control.api import risks as _risks
from launch_control.api import decisions as _decisions
from launch_control.api import weekly_reviews as _weekly_reviews
from launch_control.api import marketing as _marketing
from launch_control.api import creators as _creators
from launch_control.api import issues as _issues
from launch_control.api import playtests as _playtests
from launch_control.api import feedback as _feedback
from launch_control.api import metrics as _metrics
from launch_control.api import resources as _resources
from launch_control.api import time_sessions as _time_sessions
from launch_control.api import github as _github
from launch_control.api import portable as _portable
from launch_control.api import templates as _templates
from launch_control.responses import ErrorOut


app = FastAPI(
    title="Launch Control",
    version=__version__,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,  # not served; scripts/export_openapi.py writes docs/openapi.json for client types
    generate_unique_id_function=lambda route: route.name,
    responses={"4XX": {"model": ErrorOut}, "5XX": {"model": ErrorOut}},
)


async def _guarded(r, call):
    if r.headers.get("host") != f"127.0.0.1:{state.PORT}" or r.headers.get("origin", state.ORIGIN) != state.ORIGIN:
        return error_response(r, 403, "Invalid host or origin")
    # Decide on the path the router uses, never on request.url, which Starlette rebuilds from the Host header
    # and the request target (PYSEC-2026-161, PYSEC-2026-248; D-034).
    path = r.scope["path"]
    if path.startswith("/api/") and path not in ["/api/health", "/api/session"]:
        if not same_secret(r.cookies.get("lc_session"), state.SESSION):
            return error_response(r, 401, "No active session. Use the tab Launch Control opened, or restart it.")
        if not same_secret(r.headers.get("x-csrf"), state.CSRF):
            return error_response(r, 403, "This tab has no session. Use the tab Launch Control opened, or restart it.")
        if r.method not in ("GET", "HEAD") and r.headers.get("origin") != state.ORIGIN:
            return error_response(r, 403, "Cross-origin request rejected")
        if path.startswith("/api/v1/"):
            if start_daily_backup() and r.method not in ("GET", "HEAD"):
                await run_in_threadpool(wait_for_daily_backup)
    if r.method in ("POST", "PATCH", "PUT"):
        if not r.headers.get("content-type", "").startswith("application/json"):
            return error_response(r, 415, "JSON body required")
        # Decide on the declared size before reading anything (F8).
        length = r.headers.get("content-length")
        if length is None:
            return error_response(r, 411, "Content-Length header required")
        if not re.fullmatch(r"[0-9]{1,12}", length):
            return error_response(r, 400, "Invalid Content-Length header")
        if int(length) > MAX_BODY:
            return error_response(r, 413, f"Request body too large (limit {MAX_BODY // 1_000_000} MB)")
    try:
        return await call(r)
    except Exception:
        log.exception("%s unhandled error in %s %s", r.state.request_id, r.method, path)
        ref = r.state.request_id
        return error_response(r, 500, f"Unexpected error. Details are in the local log (reference {ref}).")


@app.middleware("http")
async def guard(r, call):
    r.state.request_id = uuid.uuid4().hex[:16]  # never taken from the client
    started = time.monotonic()
    response = await _guarded(r, call)
    log.info(
        "%s %s %s %s %dms",
        r.state.request_id,
        r.method,
        r.url.path,
        response.status_code,
        (time.monotonic() - started) * 1000,
    )
    response.headers["X-Request-ID"] = r.state.request_id
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(ApiError)
async def api_error(r, e):
    return error_response(r, e.status, e.message, e.code, e.field_errors)


@app.exception_handler(RequestValidationError)
async def validation_error(r, e):
    fields = []
    for err in e.errors():
        loc = [str(x) for x in err.get("loc", ())]
        if loc[:1] == ["body"]:
            loc = loc[1:]
        if not loc or err.get("type") == "json_invalid":
            return error_response(r, 400, "Request body must be a JSON object")
        fields.append({"field": ".".join(loc), "message": err.get("msg", "Invalid value")})
    return error_response(r, 422, "Some fields are invalid", "validation", fields)


@app.exception_handler(StarletteHTTPException)
async def http_error(r, e):
    message = e.detail if isinstance(e.detail, str) else "Request failed"
    return error_response(r, e.status_code, message)


@app.exception_handler(sqlite3.IntegrityError)
async def integrity(r, e):
    return error_response(r, 422, "Invalid or conflicting relationship", "invalid_reference")


app.include_router(_backups.router)
app.include_router(_system.router)
app.include_router(_projects.router)
app.include_router(_tasks.router)
app.include_router(_gates.router)
app.include_router(_imports.router)
app.include_router(_plan.router)
app.include_router(_events.router)
app.include_router(_recurrences.router)
app.include_router(_release.router)
app.include_router(_release_checks.router)
app.include_router(_budget.router)
app.include_router(_assets.router)
app.include_router(_risks.router)
app.include_router(_decisions.router)
app.include_router(_weekly_reviews.router)
app.include_router(_marketing.router)
app.include_router(_creators.router)
app.include_router(_issues.router)
app.include_router(_playtests.router)
app.include_router(_feedback.router)
app.include_router(_metrics.router)
app.include_router(_resources.router)
app.include_router(_time_sessions.router)
app.include_router(_github.router)
app.include_router(_portable.router)
app.include_router(_templates.router)
