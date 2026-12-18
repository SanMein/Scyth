from __future__ import annotations

import asyncio
import os

import discord
from dotenv import load_dotenv

from bot import bot, logger


@bot.event
async def on_ready() -> None:
    logger.info("Бот запущен: %s (ID: %s)", bot.user, bot.user.id if bot.user else "unknown")
    try:
        await bot.change_presence(
            status=discord.Status.online,
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="Частная Военная Компания «Military Special Forces — 043»",
            ),
        )
    except discord.HTTPException:
        logger.exception("Не удалось установить статус бота")


async def main() -> None:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Переменная BOT_TOKEN не задана. Создайте .env на основе .env.example.")

    logger.info("Запуск Scyth")
    try:
        async with bot:
            await bot.start(token, reconnect=True)
    except discord.LoginFailure as exc:
        raise RuntimeError("Discord отклонил BOT_TOKEN. Проверьте токен приложения.") from exc
    finally:
        try:
            from utils.ai_client import close_client

            await close_client()
        except Exception:
            logger.exception("Ошибка закрытия AI-клиента")
        logger.info("Scyth остановлен")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Остановка Scyth по запросу пользователя")
    except Exception:
        logger.exception("Критическая ошибка Scyth")
        raise
