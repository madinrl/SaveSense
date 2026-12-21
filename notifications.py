"""Deliver due reminder alerts from the local server, independent of browser tabs."""
import base64
import json
import os
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from threading import Event
from time import time
from uuid import uuid4

SCRIPT = Path(__file__).with_name("notify_windows.ps1")


def register_windows_app():
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\AppUserModelId\SaveSense.Desktop") as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "SaveSense")


def windows_alert(port: int, reminder_ids: list[str], check: bool = False) -> str:
    register_windows_app()
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    command = base64.b64encode(SCRIPT.read_text(encoding="utf-8").encode("utf-16-le")).decode("ascii")
    # Keep reminder content off the lock screen. The short tag groups retries.
    tag = sha256(",".join(sorted(reminder_ids)).encode("ascii")).hexdigest()[:16]
    request = {"port": port, "count": len(reminder_ids), "tag": tag, "check": check}
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
        input=json.dumps(request).encode("ascii"), capture_output=True,
        timeout=16, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise RuntimeError("Windows could not post the SaveSense alert.")
    return result.stdout.decode("utf-8-sig").strip()


Connect = Callable[[], AbstractContextManager[sqlite3.Connection]]


def desktop_alert(port: int, reminder_ids: list[str]) -> None:
    if sys.platform == "win32":
        windows_alert(port, reminder_ids)
        return
    # Fixed content only. Neither titles nor library identifiers reach the shell or lock screen.
    if sys.platform == "darwin":
        command = ["/usr/bin/osascript", "-e",
                   'display notification "Open SaveSense to review due reminders." with title "SaveSense"']
    elif sys.platform.startswith("linux"):
        command = ["notify-send", "SaveSense", "Open SaveSense to review due reminders."]
    else:
        raise RuntimeError("Desktop alerts unavailable.")
    subprocess.run(command, check=True, capture_output=True, timeout=10)


def claim_due(connect: Connect) -> tuple[str, list[str]]:
    current = time()
    stamp = datetime.fromtimestamp(current, timezone.utc).isoformat(timespec="seconds")
    with connect() as db:
        # Avoid taking a write lock during idle polls.
        pending = db.execute("""
            SELECT reminders.id
            FROM reminders LEFT JOIN reminder_alerts ON reminder_id = reminders.id
            WHERE reminders.completed IS NULL AND reminders.due <= ?
                AND reminder_alerts.delivered_at IS NULL
                AND (reminder_alerts.retry_at IS NULL OR reminder_alerts.retry_at <= ?)
            ORDER BY reminders.due, reminders.id
        """, (stamp, current)).fetchall()
        if not pending:
            return "", []
        claim = uuid4().hex
        claimed = []
        for row in pending:
            reminder_id = row["id"]
            changed = db.execute("""
                INSERT INTO reminder_alerts (reminder_id, claim, retry_at)
                SELECT id, ?, ? FROM reminders WHERE id = ? AND completed IS NULL
                ON CONFLICT(reminder_id) DO UPDATE SET claim = excluded.claim, retry_at = excluded.retry_at
                WHERE delivered_at IS NULL AND retry_at <= ?
            """, (claim, current + 45, reminder_id, current)).rowcount
            if changed:
                claimed.append(reminder_id)
        return claim, claimed


def deliver_due(connect: Connect, port: int, sender: Callable[[int, list[str]], object] = desktop_alert) -> bool:
    claim, ids = claim_due(connect)
    if not ids:
        return True
    with connect() as db:
        ids = [row["reminder_id"] for row in db.execute("""
            SELECT reminder_id FROM reminder_alerts JOIN reminders ON reminders.id = reminder_id
            WHERE claim = ? AND reminders.completed IS NULL
        """, (claim,))]
    if not ids:
        return True
    try:
        sender(port, ids)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        with connect() as db:
            db.execute("UPDATE reminder_alerts SET retry_at = ? WHERE claim = ?", (time() + 300, claim))
        return False
    recorded = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as db:
        db.execute("UPDATE reminder_alerts SET delivered_at = ? WHERE claim = ?", (recorded, claim))
    return True


def run_reminder_alerts(connect: Connect, port: int, stop: Event) -> None:
    while not stop.is_set():
        try:
            deliver_due(connect, port)
        except sqlite3.Error:
            pass
        stop.wait(5)
