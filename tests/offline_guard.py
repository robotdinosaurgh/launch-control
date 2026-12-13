"""LC-18c: refuse and report every connection that would leave this computer.

The browser tests' server runs with it (`e2e_server.py`), so every page and form they open is also a check that the
server needs no network. A refused attempt is printed with OUTGOING, and the browser tests fail on that line."""

import socket

MARK = "OUTGOING CONNECTION REFUSED"
LOOPBACK_NAMES = {None, "", "localhost", "127.0.0.1", "::1", b"localhost", b"127.0.0.1", b"::1"}


def _loopback(address):
    """True for an address on this computer: 127.0.0.0/8 and ::1. A path (AF_UNIX) never leaves it either."""
    if not isinstance(address, tuple):
        return True
    host = address[0]
    return isinstance(host, str) and (host.startswith("127.") or host in ("::1", "localhost"))


def install(report):
    """Patch the socket module; `report(text)` is called for each refused attempt. Returns a function that undoes it."""
    connect, connect_ex, getaddrinfo = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo

    def refuse(what):
        report(f"{MARK}: {what}")
        raise OSError(f"{MARK}: {what}")

    def guarded_connect(sock, address):
        if not _loopback(address):
            refuse(f"connect {address!r}")
        return connect(sock, address)

    def guarded_connect_ex(sock, address):
        if not _loopback(address):
            refuse(f"connect {address!r}")
        return connect_ex(sock, address)

    def guarded_getaddrinfo(host, *args, **kwargs):
        if host not in LOOPBACK_NAMES and not (isinstance(host, str) and host.startswith("127.")):
            refuse(f"name lookup {host!r}")
        return getaddrinfo(host, *args, **kwargs)

    socket.socket.connect, socket.socket.connect_ex = guarded_connect, guarded_connect_ex
    socket.getaddrinfo = guarded_getaddrinfo

    def undo():
        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = connect, connect_ex, getaddrinfo

    return undo
