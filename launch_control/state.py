"""Shared runtime state: paths, the bound port and origin, per-run secrets and launcher flags.

Other modules read and write these as state.NAME, so tests and the launcher change them in one place."""

import os
import pathlib
import sys
from typing import Any


def program_folders(frozen, bundle, executable, source=pathlib.Path(__file__).parent.parent):
    """(ROOT, INSTALL). ROOT holds the program's files (static/, migrations/); INSTALL is the folder the user put
    the program in. From source both are the repository. In the Windows package (LC-18d), PyInstaller puts the
    files in its _internal folder (bundle), beside LaunchControl.exe."""
    if frozen:
        return pathlib.Path(bundle), pathlib.Path(executable).parent
    return source, source


FROZEN = bool(getattr(sys, "frozen", False))
ROOT, INSTALL = program_folders(FROZEN, getattr(sys, "_MEIPASS", ""), sys.executable)
DATA = pathlib.Path(
    os.environ.get("LC_DATA", str(pathlib.Path(os.environ.get("LOCALAPPDATA", pathlib.Path.home())) / "LaunchControl"))
)
# Set by configure_origin() once the listening socket is bound; requests are refused until then.
PORT = 0
ORIGIN = ""
SERVER: Any = None  # the running uvicorn.Server, used by the shutdown endpoint
# Per-run secrets (F6). The startup TOKEN is exchanged once, within TOKEN_TTL seconds, for the
# HttpOnly session cookie plus the CSRF value; every /api/v1 request needs both. CSRF is only ever
# returned by that one exchange, so a cookie sent to another loopback port cannot be turned into access.
TOKEN_TTL = 600
TOKEN = SESSION = CSRF = ""
TOKEN_ISSUED = 0.0
TOKEN_USED = False
DAILY_BACKUPS = False  # turned on by the launcher: a daily backup on first use each day
