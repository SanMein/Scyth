from __future__ import annotations

from datetime import datetime, timedelta, timezone


def parse_duration(duration_str: str) -> timedelta:
    if not duration_str:
        raise ValueError("Пустая строка длительности")

    value_text = duration_str.strip().lower()
    if len(value_text) < 2 or not value_text[-1].isalpha() or not value_text[:-1].isdigit():
        raise ValueError(f"Неверный формат: {duration_str}")

    value = int(value_text[:-1])
    unit = value_text[-1]
    units = {
        "s": timedelta(seconds=value),
        "m": timedelta(minutes=value),
        "h": timedelta(hours=value),
        "d": timedelta(days=value),
        "w": timedelta(weeks=value),
        "y": timedelta(days=value * 365),
    }
    if unit not in units:
        raise ValueError(f"Неизвестная единица: {unit}")
    return units[unit]


def humanize_age(created_at: datetime) -> str:
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    days = (datetime.now(timezone.utc) - created_at.astimezone(timezone.utc)).days
    if days < 30:
        return f"{days} дн."
    if days < 365:
        return f"{days // 30} мес."
    return f"{days // 365} г."


def format_delta(delta: timedelta) -> str:
    total = int(delta.total_seconds())
    if total < 0:
        return "0 сек."
    if total < 60:
        return f"{total} сек."
    if total < 3600:
        return f"{total // 60} мин."
    if total < 86400:
        return f"{total // 3600} ч. {total % 3600 // 60} мин."
    return f"{total // 86400} дн. {total % 86400 // 3600} ч."


def parse_remind_time(value: str) -> tuple[timedelta | None, str | None]:
    normalized = value.strip().lower()
    if normalized.isdigit() and len(normalized) >= 10:
        try:
            target = datetime.fromtimestamp(int(normalized), tz=timezone.utc)
            delta = target - datetime.now(timezone.utc)
            if delta.total_seconds() <= 0:
                return None, "❌ Указанное время уже прошло."
            return delta, None
        except (ValueError, OSError, OverflowError):
            return None, "❌ Неверный timestamp."

    if len(normalized) >= 2 and normalized[-1].isalpha() and normalized[:-1].isdigit():
        try:
            return parse_duration(normalized), None
        except ValueError:
            pass

    return None, "❌ Неверный формат. Пример: 30s, 5m, 2h, 1d, 1w или unix timestamp."
