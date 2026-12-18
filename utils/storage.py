from __future__ import annotations

import logging
import shutil
from pathlib import Path

from config import DATA_DIR

logger = logging.getLogger("scyth.storage")


def prepare_data_directory() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for filename in ("knowledge_base.json", "reminders.json"):
        target = DATA_DIR / filename
        legacy = Path(filename)
        if target.exists() or not legacy.is_file():
            continue
        shutil.copy2(legacy, target)
        logger.info("Перенесено постоянное хранилище в %s", target)


def data_file(filename: str) -> Path:
    prepare_data_directory()
    return DATA_DIR / filename
