"""The compiled UI (built from frontend/, D-037), health, session exchange and shutdown."""

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse


from launch_control.errors import fail
from launch_control.responses import HealthOut, SessionOut, StoppingOut
from launch_control.schemas import SessionIn
from launch_control.services.session import redeem_startup_token
from launch_control import __version__, state


router = APIRouter()


@router.get("/", include_in_schema=False)
def index():
    return FileResponse(state.ROOT / "static/index.html")


@router.get("/app.js", include_in_schema=False)
def js():
    return FileResponse(state.ROOT / "static/app.js", media_type="application/javascript")


@router.get("/app.css", include_in_schema=False)
def css():
    return FileResponse(state.ROOT / "static/app.css", media_type="text/css")


@router.get("/calendar.js", include_in_schema=False)
def calendar_js():
    return FileResponse(state.ROOT / "static/calendar.js", media_type="application/javascript")


@router.get("/calendar.css", include_in_schema=False)
def calendar_css():
    return FileResponse(state.ROOT / "static/calendar.css", media_type="text/css")


@router.get("/api/health", response_model=HealthOut)
def health():
    return {"status": "ok", "version": __version__}


@router.post("/api/session", response_model=SessionOut)
def session(body: SessionIn, r: Request):
    if r.headers.get("origin") != state.ORIGIN or not redeem_startup_token(body.token):
        fail(
            "This startup link is invalid, already used or expired. Restart Launch Control to open a new session.", 403
        )
    res = JSONResponse({"csrf": state.CSRF})
    res.set_cookie("lc_session", state.SESSION, httponly=True, samesite="strict")
    return res


@router.post("/api/v1/shutdown", status_code=202, response_model=StoppingOut)
def shutdown():
    if state.SERVER is None:
        fail("Shutdown is only available when started by the launcher", 409)
    state.SERVER.should_exit = True
    return {"status": "stopping"}
