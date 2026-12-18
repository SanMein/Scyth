from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from utils.time_utils import format_delta, parse_duration, parse_remind_time


class TimeUtilsTests(unittest.TestCase):
    def test_parse_duration_units(self) -> None:
        self.assertEqual(parse_duration("30s"), timedelta(seconds=30))
        self.assertEqual(parse_duration("5m"), timedelta(minutes=5))
        self.assertEqual(parse_duration("2h"), timedelta(hours=2))
        self.assertEqual(parse_duration("1d"), timedelta(days=1))
        self.assertEqual(parse_duration("1w"), timedelta(weeks=1))
        self.assertEqual(parse_duration("1y"), timedelta(days=365))

    def test_parse_duration_rejects_invalid_values(self) -> None:
        for value in ("", "abc", "5", "5x", "-5m", "1.5h"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_duration(value)

    def test_format_delta(self) -> None:
        self.assertEqual(format_delta(timedelta(seconds=35)), "35 сек.")
        self.assertEqual(format_delta(timedelta(minutes=2)), "2 мин.")
        self.assertEqual(format_delta(timedelta(hours=3, minutes=4)), "3 ч. 4 мин.")
        self.assertEqual(format_delta(timedelta(days=2, hours=5)), "2 дн. 5 ч.")

    def test_parse_remind_time_relative(self) -> None:
        delta, error = parse_remind_time("10m")
        self.assertEqual(error, None)
        self.assertEqual(delta, timedelta(minutes=10))

    def test_parse_remind_time_timestamp(self) -> None:
        timestamp = int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp())
        delta, error = parse_remind_time(str(timestamp))
        self.assertIsNone(error)
        self.assertIsNotNone(delta)
        self.assertGreater(delta.total_seconds(), 3500)

    def test_parse_remind_time_rejects_past_timestamp(self) -> None:
        delta, error = parse_remind_time("1000000000")
        self.assertIsNone(delta)
        self.assertIsNotNone(error)


if __name__ == "__main__":
    unittest.main()
