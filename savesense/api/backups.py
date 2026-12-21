from __future__ import annotations

import shutil
import sqlite3
from tempfile import TemporaryFile
from typing import TYPE_CHECKING, BinaryIO, cast

from library_backup import MAX_ARCHIVE, read_backup, write_backup
from savesense.core.clock import now

from . import server as runtime

if TYPE_CHECKING:
    from .server import Handler


def download_backup(self: Handler, previous: str | None = None) -> None:
    if self.headers.get("Sec-Fetch-Site") not in {None, "same-origin", "none"}:
        return self.send_json(403, {"error": "Download your backup from SaveSense."})
    filename = f"SaveSense-{'before-restore-' if previous else ''}{now()[:10]}.zip"
    try:
        file: BinaryIO
        if previous:
            file = (runtime.data_root() / "backups" / (previous + ".zip")).open("rb")
            file.seek(0, 2)
        else:
            file = cast(BinaryIO, TemporaryFile(dir=runtime.data_root()))
            try:
                with runtime.connect() as db:
                    db.execute("BEGIN")
                    write_backup(db, file)
            except (OSError, sqlite3.Error):
                file.close()
                raise
        with file:
            length = file.tell()
            file.seek(0)
            self.send_headers(
                200, length, "application/zip", {"Content-Disposition": f'attachment; filename="{filename}"'}
            )
            try:
                shutil.copyfileobj(file, self.wfile, length=1024 * 1024)
            except (ConnectionError, TimeoutError):
                pass
    except FileNotFoundError:
        self.send_json(404, {"error": "This backup could not be found."})
    except (OSError, sqlite3.Error):
        self.send_json(500, {"error": "SaveSense could not prepare the backup."})


def preview_backup(self: Handler) -> None:
    if not self.valid_local_write():
        return self.send_json(403, {"error": "Open SaveSense on localhost."})
    file = None
    try:
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= MAX_ARCHIVE:
            return self.send_json(413, {"error": "Choose a SaveSense backup ZIP no larger than 1 GB."})
        if self.headers.get_content_type() != "application/zip":
            return self.send_json(415, {"error": "Choose a SaveSense backup ZIP."})
        file = cast(BinaryIO, TemporaryFile(dir=runtime.data_root()))
        self.connection.settimeout(45)
        remaining = length
        while remaining:
            chunk = self.rfile.read(min(remaining, 1024 * 1024))
            if not chunk:
                raise ValueError("The backup upload was incomplete.")
            file.write(chunk)
            remaining -= len(chunk)
        plan = read_backup(file)
        ticket = self.restore_uploads().stage(plan)
        file = None  # The staged restore now owns the file.
        self.send_json(200, {**plan.summary(), "ticket": ticket})
    except ValueError as exc:
        self.send_json(400, {"error": str(exc)})
    except OSError:
        self.send_json(500, {"error": "SaveSense could not preview the backup."})
    finally:
        if file is not None:
            file.close()
