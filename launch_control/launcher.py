"""Process startup: port, instance lock, health check, browser and the uvicorn server."""

import os, sys, sqlite3, json, pathlib, argparse, webbrowser, threading, socket, time
import traceback
import urllib.request
import uvicorn


from launch_control.api.app import app
from launch_control.logs import close_logging, configure_logging, log
from launch_control.services.backups import init, wait_for_daily_backup
from launch_control.services.session import new_run_secrets
from launch_control import __version__, state


# Launcher -------------------------------------------------------------------
# Exit codes for main(): 0 normal stop, 1 startup error, 2 bad configuration,
# 3 another instance uses this data directory, 4 the requested port is unavailable.


class StartupError(Exception):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


def configure_origin(port):
    state.PORT = port
    state.ORIGIN = f"http://127.0.0.1:{port}"


def requested_port(env=os.environ):
    """LC_PORT pins a port; unset or empty means a random free port (0)."""
    raw = env.get("LC_PORT", "").strip()
    if not raw:
        return 0
    if not raw.isdigit() or not 1 <= int(raw) <= 65535:
        raise StartupError(f"LC_PORT must be a number from 1 to 65535, not {raw!r}.", 2)
    return int(raw)


def bind_socket(port):
    """Bind 127.0.0.1:port (0 = OS-chosen free port). Never touches whatever already holds a port."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: no other socket may share the port
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        sock.bind(("127.0.0.1", port))
    except OSError as e:
        sock.close()
        raise StartupError(
            f"Port {port} is already in use or not permitted ({e.strerror or e}). "
            "Unset LC_PORT to use a random free port, or choose another.",
            4,
        ) from None
    sock.set_inheritable(False)
    return sock


class InstanceLock:
    """Exclusive lock on DATA/instance.lock, released by the OS if the process dies."""

    def __init__(self, folder):
        self.path = pathlib.Path(folder) / "instance.lock"
        self.handle = None

    def acquire(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.path, "a+b")
        try:
            if sys.platform == "win32":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            raise StartupError(
                "Launch Control is already running with this data folder. Use its browser tab, or stop it "
                "(Quit in the app, or Ctrl+C in its console window) and start again.",
                3,
            ) from None
        self.handle = handle
        return self

    def release(self):
        if self.handle is None:
            return
        try:
            if sys.platform == "win32":
                import msvcrt

                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
        finally:
            self.handle.close()
            self.handle = None


_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # loopback must never go via a proxy


def check_health(origin, timeout=2):
    try:
        with _NO_PROXY.open(origin + "/api/health", timeout=timeout) as r:
            return r.status == 200 and json.load(r).get("status") == "ok"
    except (OSError, ValueError):
        return False


def wait_healthy(origin, server, deadline=20.0, check=check_health, sleep=time.sleep):
    """Poll the health route until it answers, the server stops, or the deadline passes."""
    end = time.monotonic() + deadline
    while time.monotonic() < end and not server.should_exit:
        if check(origin):
            return True
        sleep(0.1)
    return False


def after_start(server, open_browser, smoke, wait=wait_healthy, opener=webbrowser.open):
    """Runs beside the server: open the browser only after the health check passes.

    Returns "ready", "stopped" (a stop was requested before it was ready) or "failed".
    """
    if not wait(state.ORIGIN, server):
        if server.should_exit:
            return "stopped"
        print("Launch Control did not become ready; stopping.", flush=True)
        server.should_exit = True
        return "failed"
    print(f"Launch Control is ready at {state.ORIGIN} (Ctrl+C or Quit in the app to stop)", flush=True)
    if smoke:
        print("Smoke check passed: server answered the health check.", flush=True)
        server.should_exit = True
    elif open_browser and not opener(state.ORIGIN + "/#" + state.TOKEN):
        print("Could not open a browser. Restart Launch Control to try again.", flush=True)
    return "ready"


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="LaunchControl.exe" if state.FROZEN else "app.py", description="Start Launch Control on 127.0.0.1."
    )
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    parser.add_argument("--smoke", action="store_true", help="start, pass the health check, then stop (exit 0)")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    lock = InstanceLock(state.DATA)
    sock = None
    try:
        port = requested_port()
        new_run_secrets()
        lock.acquire()
        configure_logging(state.DATA / "logs")
        log.info("starting version=%s python=%s", __version__, sys.version.split()[0])
        upgraded = init()
        if upgraded["backup"]:
            log.info("database upgraded v%s->v%s backup=%s", upgraded["from"], upgraded["to"], upgraded["backup"])
            print(
                f"Database upgraded from v{upgraded['from']} to v{upgraded['to']}. "
                f"Pre-upgrade backup: backups/{upgraded['backup']}",
                flush=True,
            )
        sock = bind_socket(port)
        configure_origin(sock.getsockname()[1])
        log.info("listening on 127.0.0.1:%s", state.PORT)
        state.DAILY_BACKUPS = not args.smoke  # daily backup on first use each day (GA-9)
        # Not asyncio's default loop on Windows: when a browser drops an answer, that one can lose count of its
        # connections, and then the server never stops (D-069).
        config = uvicorn.Config(app, access_log=False, log_level="warning", loop="asyncio:SelectorEventLoop")
        state.SERVER = uvicorn.Server(config)
        outcome: dict[str, str] = {}
        helper = threading.Thread(
            target=lambda: outcome.update(value=after_start(state.SERVER, not args.no_browser, args.smoke)), daemon=True
        )
        helper.start()
        state.SERVER.run(sockets=[sock])
        helper.join(timeout=5)
        wait_for_daily_backup()  # before the lock is released: nothing else may use the folder until it is written
        log.info("stopped (%s)", outcome.get("value", "no health check"))
        print("Launch Control stopped.", flush=True)
        return 1 if outcome.get("value") == "failed" else 0
    except StartupError as e:
        print(str(e), flush=True)
        return e.code
    except (RuntimeError, sqlite3.Error, OSError) as e:
        log.error("could not start: %s", e)
        print(f"Launch Control could not start: {e}", flush=True)
        return 1
    finally:
        state.SERVER = None
        state.DAILY_BACKUPS = False
        close_logging()
        if sock is not None:
            sock.close()
        lock.release()


def typed_at_console(stdin, stdout=None):
    """Whether someone can press Enter in a console window. On Windows, isatty() is also true for NUL; a console
    window also has a size, which NUL and a pipe do not."""
    stdout = sys.stdout if stdout is None else stdout
    try:
        if stdin is None or stdout is None or not stdin.isatty():
            return False
        os.get_terminal_size(stdout.fileno())
        return True
    except (AttributeError, OSError, ValueError):
        return False


def hold_window(code, frozen=None, stdin=None, prompt=input, console=typed_at_console):
    """The package's console window closes when the program ends (start.bat pauses instead). After a failure,
    keep it open until Enter, so the message can be read. Not when nobody can press Enter."""
    frozen = state.FROZEN if frozen is None else frozen
    stdin = sys.stdin if stdin is None else stdin
    if code and frozen and console(stdin):
        try:
            prompt("Press Enter to close this window.")
        except (EOFError, KeyboardInterrupt):
            pass
    return code


def run(argv=None, start=None):
    """Entry point of app.py and of the package: main(), with an unexpected error printed instead of lost."""
    try:
        code = (start or main)(argv)
    except SystemExit as e:  # argparse, on a wrong argument or --help
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except Exception:
        traceback.print_exc()
        code = 1
    return hold_window(code)
