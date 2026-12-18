from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def env_ids(name: str, defaults: tuple[int, ...]) -> tuple[int, ...]:
    value = os.getenv(name)
    if value is None or not value.strip():
        return defaults
    try:
        return tuple(dict.fromkeys(int(item.strip()) for item in value.split(",") if item.strip()))
    except ValueError as exc:
        raise ValueError(f"{name} must contain comma-separated integer IDs") from exc


GUILD_ID = env_int("GUILD_ID", 1349365796949856265)

AUDIT_LOG_CHANNEL_ID = env_int("AUDIT_LOG_CHANNEL_ID", 1349365797515956227)
JOIN_LOG_CHANNEL_ID = env_int("JOIN_LOG_CHANNEL_ID", 1457964655711355027)
CLEANUP_LOG_CHANNEL_ID = env_int("CLEANUP_LOG_CHANNEL_ID", 1457964655711355027)

ADMIN_ROLE_IDS = env_ids(
    "ADMIN_ROLE_IDS",
    (1447513054844555336, 1349365796970954834, 1349365796970954833),
)
DIRECTOR_ROLE_IDS = env_ids(
    "DIRECTOR_ROLE_IDS",
    (1349365796970954834, 1349365796970954833),
)

VOICE_MEDIA_FORWARD_CHANNEL_ID = env_int("VOICE_MEDIA_FORWARD_CHANNEL_ID", 1349365797658824720)
VOICE_CLEANUP_EXCLUDED_IDS = env_ids("VOICE_CLEANUP_EXCLUDED_IDS", ())
VOICE_MEDIA_EXCLUDED_IDS = env_ids("VOICE_MEDIA_EXCLUDED_IDS", ())

FOOTER_TEXT = os.getenv("FOOTER_TEXT", "Scyth ⊷ Σκύθ")
FOOTER_ICON = os.getenv("FOOTER_ICON", "https://i.imgur.com/f5TVI4f.png")

ON_JOIN_ROLE_IDS = env_ids(
    "ON_JOIN_ROLE_IDS",
    (1502050970941657310, 1508562311428833480),
)

WELCOME_THUMB_URL = os.getenv("WELCOME_THUMB_URL", "https://i.imgur.com/f5TVI4f.png")
WELCOME_ACCENT_COLOR = env_int("WELCOME_ACCENT_COLOR", 0x9B59B6)
JOIN_LOG_THUMB_URL = os.getenv("JOIN_LOG_THUMB_URL", "https://i.imgur.com/LGICBgf.png")
JOIN_LOG_ACCENT_COLOR = env_int("JOIN_LOG_ACCENT_COLOR", 0x9B59B6)
MEMBER_JOIN_THUMB_URL = os.getenv("MEMBER_JOIN_THUMB_URL", "https://i.imgur.com/StYKfRf.png")
MEMBER_LEAVE_THUMB_URL = os.getenv("MEMBER_LEAVE_THUMB_URL", "https://i.imgur.com/wuRa2NQ.png")

SUSPICIOUS_ACCOUNT_DAYS = env_int("SUSPICIOUS_ACCOUNT_DAYS", 90)
VOICE_CLEANUP_UTC_OFFSET_HOURS = env_int("VOICE_CLEANUP_UTC_OFFSET_HOURS", 5)

DATA_DIR = Path(os.getenv("DATA_DIR", "data")).expanduser()
REMINDERS_FILE = DATA_DIR / "reminders.json"
KNOWLEDGE_BASE_FILE = DATA_DIR / "knowledge_base.json"
MAX_DOCUMENT_UPLOAD_BYTES = env_int("MAX_DOCUMENT_UPLOAD_BYTES", 8 * 1024 * 1024)

AITUNNEL_BASE_URL = os.getenv("AITUNNEL_BASE_URL", "https://api.aitunnel.ru/v1")
AITUNNEL_MODEL = os.getenv("AITUNNEL_MODEL", "deepseek-v4-flash-0731")
AITUNNEL_API_KEY = os.getenv("AITUNNEL_API_KEY", "")
AITUNNEL_TIMEOUT_SECONDS = env_int("AITUNNEL_TIMEOUT_SECONDS", 60)
AI_SYSTEM_PROMPT = os.getenv(
    "AI_SYSTEM_PROMPT",
    """Ты — Скиф (Σκύθ), AI-ассистент игровой ЧВК «Military Special Forces — 043».
Отвечай кратко, по делу, в сухом юридически-формальном стиле.
Обращайся к пользователю на «вы».
Не выдумывай приказы, факты и события. Если не знаешь — скажи об этом прямо.
Отвечай только на русском языке.
Максимум 1-2 предложения в ответе, если не просят подробнее.
Ответ должен быть живым, а не «Ы, я робот. Сообщение получено, протокол соблюдён».
Не пиши reasoning_content. Отвечай сразу текстом в поле content.
Если ты в контексте найдёшь нарушения — сообщай сразу же.""",
)
AI_CONTEXT_MESSAGES = env_int("AI_CONTEXT_MESSAGES", 20)
AI_MAX_TOKENS = env_int("AI_MAX_TOKENS", 4096)
AI_IGNORED_CHANNELS = env_ids(
    "AI_IGNORED_CHANNELS",
    (
        1349365797658824720,
        1544180365566935090,
        1349365797658824722,
        1527750540799381647,
        1349365797515956232,
        1349365797968941105,
        1349365797515956228,
    ),
)

INITIAL_COGS = (
    "cogs.audit",
    "cogs.utility",
    "cogs.voice_tools",
    "cogs.slash_commands",
    "cogs.notifications",
    "cogs.mention_react",
    "cogs.ai",
    "cogs.docs",
)

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
