"""Local rotating log with secrets and local paths redacted."""

import pathlib
import logging, logging.handlers


from launch_control import state


# Logging --------------------------------------------------------------------
# Local rotating log in DATA/logs. Request lines carry id, method, path (no query), status and
# duration; never bodies. Secrets and local paths are redacted from every formatted line.

log = logging.getLogger("launch_control")


log.addHandler(logging.NullHandler())


log.propagate = False


class RedactingFormatter(logging.Formatter):
    def format(self, record):
        text = super().format(record)
        for secret in (state.TOKEN, state.SESSION, state.CSRF):
            text = text.replace(secret, "[redacted]")
        # The program's files lie inside its folder in the package, so the longer path is replaced first.
        for path, label in (
            (state.DATA, "<data>"),
            (state.ROOT, "<app>"),
            (state.INSTALL, "<app>"),
            (pathlib.Path.home(), "<home>"),
        ):
            for form in {str(path), path.as_posix()}:
                text = text.replace(form, label)
        return text


def configure_logging(folder):
    close_logging()
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        folder / "launch-control.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    return log


def close_logging():
    for h in list(log.handlers):
        if not isinstance(h, logging.NullHandler):
            log.removeHandler(h)
            h.close()
