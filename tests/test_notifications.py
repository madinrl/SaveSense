import subprocess
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import notifications
import server
from evaluation.fixtures import insert, library
from library_workflows import reminder_calendar


class DesktopAlerts(unittest.TestCase):
    def test_dispatch_and_privacy(self) -> None:
        for platform, program in (("darwin", "/usr/bin/osascript"), ("linux", "notify-send")):
            with (
                patch.object(notifications.sys, "platform", platform),
                patch("notifications.subprocess.run") as run,
            ):
                notifications.desktop_alert(8765, ["private-id"])
                args = run.call_args.args[0]
                self.assertEqual(args[0], program)
                self.assertNotIn("private-id", str(args))
                self.assertNotIn("shell", run.call_args.kwargs)
                self.assertTrue(run.call_args.kwargs["check"])
        with (
            patch.object(notifications.sys, "platform", "win32"),
            patch("notifications.windows_alert") as alert,
        ):
            notifications.desktop_alert(8765, ["fixture"])
            alert.assert_called_once_with(8765, ["fixture"])

    def test_unavailable_desktop_keeps_open_reminder_and_calendar(self) -> None:
        for error in (
            FileNotFoundError(),
            subprocess.CalledProcessError(1, "notify-send"),
            subprocess.TimeoutExpired("notify-send", 10),
        ):
            with self.subTest(error=type(error).__name__), library() as db:
                item = insert(db, "Private title", "Private body")
                due = datetime.now(timezone.utc) + timedelta(minutes=1)
                reminder = server.approve_reminder(
                    db, {"item_id": item, "title": "Private reminder", "due": due.isoformat()}
                )["id"]
                db.commit()
                with (
                    patch.object(notifications.sys, "platform", "linux"),
                    patch("notifications.subprocess.run", side_effect=error) as send,
                    patch("notifications.time", return_value=due.timestamp() + 1) as clock,
                ):
                    self.assertFalse(notifications.deliver_due(server.connect, 8765))
                    self.assertNotIn("Private", str(send.call_args))
                    self.assertNotIn(reminder, str(send.call_args))
                    self.assertIsNone(db.execute("SELECT delivered_at FROM reminder_alerts").fetchone()[0])
                    row = db.execute("""SELECT reminders.*, items.title source FROM reminders
                                        JOIN items ON items.id=reminders.item_id WHERE completed IS NULL""").fetchone()
                    self.assertIn(b"BEGIN:VEVENT", reminder_calendar(row))
                    notifications.deliver_due(server.connect, 8765)
                    send.assert_called_once()
                    clock.return_value += 301
                    send.side_effect = None
                    self.assertTrue(notifications.deliver_due(server.connect, 8765))
                    notifications.deliver_due(server.connect, 8765)
                    self.assertEqual(send.call_count, 2)
                    self.assertIsNotNone(db.execute("SELECT delivered_at FROM reminder_alerts").fetchone()[0])
