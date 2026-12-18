from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from utils import reminders


class ReminderStorageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "reminders.json"
        self.patch = patch.object(reminders, "REMINDERS_FILE", self.path)
        self.patch.start()

    async def asyncTearDown(self) -> None:
        self.patch.stop()
        self.temp_dir.cleanup()

    async def test_add_list_and_remove(self) -> None:
        fire_at = datetime.now(timezone.utc) + timedelta(minutes=5)
        await reminders.add_reminder(
            reminder_id="abc123",
            user_id=1001,
            channel_id=2001,
            guild_id=3001,
            fire_at=fire_at,
            text="Проверить отчёт",
        )

        all_reminders = await reminders.load_reminders()
        self.assertIn("abc123", all_reminders)
        self.assertEqual(all_reminders["abc123"]["user_id"], 1001)
        self.assertIn("abc123", await reminders.get_user_reminders(1001))
        self.assertEqual(await reminders.get_user_reminders(9999), {})

        removed = await reminders.remove_reminder("abc123")
        self.assertIsNotNone(removed)
        self.assertEqual(await reminders.load_reminders(), {})

    async def test_add_requires_timezone(self) -> None:
        with self.assertRaises(ValueError):
            await reminders.add_reminder(
                reminder_id="naive",
                user_id=1001,
                channel_id=2001,
                guild_id=3001,
                fire_at=datetime.now(),
                text="Invalid",
            )

    async def test_atomic_file_write_leaves_no_temporary_files(self) -> None:
        await reminders.save_reminders({"one": {"user_id": 1}})
        self.assertTrue(self.path.exists())
        self.assertFalse(any(self.path.parent.glob("*.tmp")))


if __name__ == "__main__":
    unittest.main()
