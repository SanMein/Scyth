from __future__ import annotations

import logging

import discord
from discord.ext import commands

from config import GUILD_ID, INITIAL_COGS, LOG_LEVEL

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="[%(asctime)s] %(levelname)s: %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger("scyth")


class ScythBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.guilds = True
        intents.guild_messages = True
        intents.message_content = True
        intents.members = True
        intents.presences = True
        intents.invites = True
        intents.voice_states = True
        super().__init__(command_prefix="//", intents=intents)

    async def setup_hook(self) -> None:
        from utils.storage import prepare_data_directory

        prepare_data_directory()

        for extension in INITIAL_COGS:
            try:
                await self.load_extension(extension)
            except Exception:
                logger.exception("Не удалось загрузить расширение %s", extension)
                raise
            logger.info("Загружено расширение: %s", extension)

        guild = discord.Object(id=GUILD_ID)
        self.tree.copy_global_to(guild=guild)
        synced = await self.tree.sync(guild=guild)
        logger.info("Синхронизировано slash-команд: %s (сервер %s)", len(synced), GUILD_ID)

        self.tree.clear_commands(guild=None)
        await self.tree.sync()
        logger.info("Глобальный реестр slash-команд очищен")


bot = ScythBot()
