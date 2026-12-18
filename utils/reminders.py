from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import REMINDERS_FILE

logger = logging.getLogger("scyth.reminders")
_storage_lock = asyncio.Lock()


def _read_sync(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except json.JSONDecodeError as exc:
        logger.exception("Файл напоминаний содержит некорректный JSON: %s", path)
        raise RuntimeError(f"Файл напоминаний повреждён: {path}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"Некорректная структура файла напоминаний: {path}")
    return data


def _write_sync(path: Path, data: dict[str, dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=4)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


async def load_reminders() -> dict[str, dict[str, Any]]:
    async with _storage_lock:
        return await asyncio.to_thread(_read_sync, REMINDERS_FILE)


async def save_reminders(data: dict[str, dict[str, Any]]) -> None:
    async with _storage_lock:
        await asyncio.to_thread(_write_sync, REMINDERS_FILE, data)


async def add_reminder(
    *,
    reminder_id: str,
    user_id: int,
    channel_id: int,
    guild_id: int,
    fire_at: datetime,
    text: str,
) -> None:
    if fire_at.tzinfo is None:
        raise ValueError("Время напоминания должно содержать часовой пояс.")
    async with _storage_lock:
        data = await asyncio.to_thread(_read_sync, REMINDERS_FILE)
        data[reminder_id] = {
            "user_id": user_id,
            "channel_id": channel_id,
            "guild_id": guild_id,
            "fire_at": fire_at.astimezone(timezone.utc).isoformat(),
            "text": text,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await asyncio.to_thread(_write_sync, REMINDERS_FILE, data)


async def remove_reminder(reminder_id: str) -> dict[str, Any] | None:
    async with _storage_lock:
        data = await asyncio.to_thread(_read_sync, REMINDERS_FILE)
        removed = data.pop(reminder_id, None)
        if removed is not None:
            await asyncio.to_thread(_write_sync, REMINDERS_FILE, data)
        return removed


async def get_user_reminders(user_id: int) -> dict[str, dict[str, Any]]:
    data = await load_reminders()
    return {
        reminder_id: reminder
        for reminder_id, reminder in data.items()
        if int(reminder.get("user_id", 0)) == user_id
    }
