"""Local telemetry with a fixed schema. Never pass request or exception text to logging."""
import json
import logging
import re
from logging.handlers import RotatingFileHandler
from time import perf_counter
from uuid import uuid4


MAX_BYTES = 1024 * 1024
BACKUPS = 3
ROUTES = re.compile(
    r"/api/(?:health|diagnostics|import-review|tasks|suggestions|capture/save|chat(?:/compare)?"
    r"|account/(?:session|login|logout|password|delete|register)"
    r"|backup(?:/preview|/discard|/restore|/previous/:id)?"
    r"|collections(?:/suggest|/:id(?:/rename)?)?"
    r"|items(?:/:id(?:/(?:collections|file|ocr|page-text|tags|task|favorite|edit|suggestions/:id/dismiss))?)?"
    r"|reminders(?:/:id/(?:calendar|snooze|reopen|complete))?)"
)


def route_name(path):
    # Unknown paths (including arbitrary filenames) must never reach the log.
    path = path.partition("?")[0]
    route = re.sub(r"(?<=/)[a-f0-9]{32}(?=/|$)", ":id", path)
    return route if ROUTES.fullmatch(route) else "other"


def create_logger(directory, port):
    directory.mkdir(parents=True, exist_ok=True)
    # Different ports may run simultaneously. Avoid sharing a rotating file.
    logger = logging.Logger("savesense", logging.INFO)
    logger.propagate = False
    handler = RotatingFileHandler(directory / f"server-{port}.log", maxBytes=MAX_BYTES,
                                  backupCount=BACKUPS, encoding="utf-8", delay=True)
    logger.addHandler(handler)
    return logger


def record(logger, route, status, started, error_type=None, request_id=None):
    line = json.dumps({
        "request_id": request_id or uuid4().hex,
        "route": route,
        "status": status,
        "duration_ms": round((perf_counter() - started) * 1000, 3),
        "error_class": error_type.__name__ if error_type else None,
    })
    if error_type:
        # Tracebacks include exception messages, file paths and source lines.
        logger.exception(line, exc_info=False)
    else:
        logger.info(line)
