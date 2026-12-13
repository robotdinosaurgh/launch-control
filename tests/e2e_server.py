"""Start the real launcher for the browser tests, writing the one-time startup URL to a file instead of
opening a browser. Usage: python e2e_server.py <url-file>. LC_DATA must name a temporary data folder."""

import pathlib
import sys
import webbrowser

import offline_guard

out = pathlib.Path(sys.argv[1])

# LC-18c: the server gets no network. A refused attempt is printed, and the browser tests fail on it.
offline_guard.install(lambda text: print(text, file=sys.stderr, flush=True))


def capture(url, *args, **kwargs):
    out.write_text(url, encoding="utf-8")
    return True


# Patched before the launcher is imported: after_start() binds webbrowser.open as its default at definition time.
webbrowser.open = capture
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from launch_control import launcher  # noqa: E402

sys.exit(launcher.main([]))
