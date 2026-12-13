"""A project file on its way in (LC-17, D-066).

A project file can be larger than one request may be, so the browser sends it in parts. They stay JSON, like every other
request, so the checks on requests need no exception. One file can be on its way at a time: a new one replaces it, as
with a restore. Its name is not kept, and what is left of it is removed when it is imported, given up, or at the next
start."""

import pathlib
import shutil
import threading
from typing import Any

from launch_control import state
from launch_control.errors import fail
from launch_control.logs import log
from launch_control.repository import uid
from launch_control.services.attachments import decode

MAX_ARCHIVE = 100_000_000  # spec §7
PART = 6_000_000  # a request body holds 12 MB, and base64 adds a third
GONE = "This file is no longer here. Choose it again"
# Held while a file is read too, so that it cannot be replaced under a check.
LOCK = threading.RLock()
_pending: dict[str, Any] = {}


def _folder() -> pathlib.Path:
    return state.DATA / "import-staging"


def clear() -> None:
    with LOCK:
        _pending.clear()
        if _folder().exists():
            for f in _folder().iterdir():
                try:
                    f.unlink(missing_ok=True)
                except OSError:  # a virus scanner can still hold it; the next start removes it
                    log.warning("a file in %s could not be removed yet", _folder().name)


def start(size: int) -> str:
    """Make room for a file of this many bytes."""
    if size > MAX_ARCHIVE:
        fail(f"The file is too large (at most {MAX_ARCHIVE // 1_000_000} MB)", 413, field="size")
    with LOCK:
        clear()
        _folder().mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(_folder()).free < 2 * size:
            fail("There is not enough free disk space for this file", 409)
        i: str = uid()
        path = _folder() / f"{i}.zip"
        path.touch()
        _pending.update(id=i, path=path, size=size, received=0)
        return i


def add(i: str, offset: int, content: str) -> int:
    """Append one part; return how many bytes there are now. Parts come in order, and none twice."""
    data = decode(content)
    if len(data) > PART:
        fail(f"A part can have at most {PART // 1_000_000} MB", 413, field="content")
    with LOCK:
        _known(i)
        if offset != _pending["received"] or offset + len(data) > _pending["size"]:
            fail("The parts of the file did not arrive in order. Choose it again", 409)
        with open(_pending["path"], "ab") as f:
            f.write(data)
        _pending["received"] += len(data)
        received: int = _pending["received"]
        return received


def _known(i: str) -> None:
    if _pending.get("id") != i:
        fail(GONE, 404)


def complete(i: str) -> pathlib.Path:
    """The whole file. Hold LOCK while it is used."""
    _known(i)
    if _pending["received"] != _pending["size"]:
        fail("The file did not arrive completely. Choose it again", 409)
    path: pathlib.Path = _pending["path"]
    return path


def discard(i: str) -> None:
    with LOCK:
        _known(i)
        clear()
