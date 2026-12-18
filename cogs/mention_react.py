from __future__ import annotations

import logging
import random

import discord
from discord.ext import commands

from config import GUILD_ID

logger = logging.getLogger("scyth.mention_react")

REPLIES = (
    "Булка 200",
    "Старый 200",
    "Скрипт 200",
)


class MentionReact(commands.Cog, name="Реакция на упоминание"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        if message.guild.id != GUILD_ID:
            return
        if self.bot.user is None or self.bot.user not in message.mentions:
            return
        if (
            message.reference
            and isinstance(message.reference.resolved, discord.Message)
            and message.reference.resolved.author.id == self.bot.user.id
        ):
            return

        reply = random.choice(REPLIES)
        try:
            await message.reply(
                reply,
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.Forbidden:
            logger.warning("Нет прав ответить в канале %s", message.channel.id)
        except discord.HTTPException:
            logger.exception("Ошибка ответа на упоминание в канале %s", message.channel.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MentionReact(bot))
