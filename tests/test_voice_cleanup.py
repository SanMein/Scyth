from __future__ import annotations

import unittest
from datetime import timedelta

from cogs.voice_tools import VOICE_CLEANUP_TIME


class VoiceCleanupScheduleTests(unittest.TestCase):
    def test_cleanup_is_scheduled_at_midnight_utc_plus_five(self) -> None:
        self.assertEqual(VOICE_CLEANUP_TIME.hour, 0)
        self.assertEqual(VOICE_CLEANUP_TIME.minute, 0)
        self.assertEqual(VOICE_CLEANUP_TIME.tzinfo.utcoffset(None), timedelta(hours=5))


if __name__ == "__main__":
    unittest.main()
