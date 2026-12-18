from __future__ import annotations

from datetime import time as clock_time, timedelta, timezone

import discord
from discord.ext import commands, tasks

from bot import logger
from config import (
    GUILD_ID,
    JOIN_LOG_ACCENT_COLOR,
    VOICE_CLEANUP_UTC_OFFSET_HOURS,
    VOICE_CLEANUP_EXCLUDED_IDS,
    VOICE_MEDIA_EXCLUDED_IDS,
    VOICE_MEDIA_FORWARD_CHANNEL_ID,
)
from utils.containers import build_container

CLEANUP_TIMEZONE = timezone(timedelta(hours=VOICE_CLEANUP_UTC_OFFSET_HOURS))
VOICE_CLEANUP_TIME = clock_time(hour=0, minute=0, tzinfo=CLEANUP_TIMEZONE)

MEDIA_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".mp4",
    ".mov",
    ".webm",
    ".mkv",
}

VOICE_MESSAGE_CONTENT_TYPES = {
    "audio/ogg",
    "audio/mpeg",
    "audio/wav",
    "audio/mp4",
}


class VoiceTools(commands.Cog, name="Голосовые"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.auto_clear_voice.start()

    def cog_unload(self) -> None:
        self.auto_clear_voice.cancel()

    @tasks.loop(time=VOICE_CLEANUP_TIME)
    async def auto_clear_voice(self) -> None:
        guild = self.bot.get_guild(GUILD_ID)
        if guild is None:
            logger.warning("Гильдия не найдена — автоочистка голосовых каналов пропущена.")
            return

        moved_total = 0
        channels_touched = 0
        voice_channels = [
            channel
            for channel in guild.channels
            if isinstance(channel, (discord.VoiceChannel, discord.StageChannel))
        ]
        for voice_channel in voice_channels:
            if voice_channel.id in VOICE_CLEANUP_EXCLUDED_IDS or not voice_channel.members:
                continue
            channels_touched += 1
            for member in list(voice_channel.members):
                try:
                    await member.move_to(None, reason=f"Плановая очистка голосовых каналов (00:00 UTC{VOICE_CLEANUP_UTC_OFFSET_HOURS:+03d}:00)")
                    moved_total += 1
                except discord.Forbidden:
                    logger.warning("Нет прав переместить %s из %s", member, voice_channel.name)
                except discord.HTTPException:
                    logger.exception("Ошибка отключения участника %s из %s", member, voice_channel.name)

        logger.info(
            "Автоочистка голосовых каналов завершена: каналов=%s, участников=%s",
            channels_touched,
            moved_total,
        )

    @auto_clear_voice.before_loop
    async def before_auto_clear(self) -> None:
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None or message.guild.id != GUILD_ID:
            return
        if not message.attachments:
            return

        parent = getattr(message.channel, "parent", None)
        if not isinstance(parent, discord.VoiceChannel):
            return
        if parent.id in VOICE_MEDIA_EXCLUDED_IDS:
            return

        target = self.bot.get_channel(VOICE_MEDIA_FORWARD_CHANNEL_ID)
        if not isinstance(target, discord.TextChannel):
            return

        media = [attachment for attachment in message.attachments if self._is_media(attachment)]
        if not media:
            return

        files: list[discord.File] = []
        for attachment in media:
            try:
                files.append(await attachment.to_file())
            except (discord.Forbidden, discord.HTTPException):
                logger.exception("Не удалось загрузить вложение %s", attachment.filename)

        if not files:
            return

        text = (
            "# 📎 Медиа из голосового чата\n"
            f"> **Отправитель:** {message.author.display_name} | {message.author.mention}\n"
            f"> **Канал:** {parent.mention}\n"
            f"> **Сообщение:** [перейти]({message.jump_url})\n"
            f"> **Файлов:** {len(files)}"
        )

        batches = [files[index:index + 10] for index in range(0, len(files), 10)]
        try:
            for index, batch in enumerate(batches, 1):
                batch_text = text if len(batches) == 1 else f"{text}\n> **Пакет:** {index}/{len(batches)}"
                view = build_container(
                    batch_text,
                    thumb_url=None,
                    accent_color=JOIN_LOG_ACCENT_COLOR,
                )
                await target.send(
                    view=view,
                    files=batch,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
        except discord.HTTPException:
            logger.exception("Ошибка пересылки медиа из сообщения %s", message.id)
        finally:
            for file in files:
                file.close()

    @staticmethod
    def _is_media(attachment: discord.Attachment) -> bool:
        filename = (attachment.filename or "").casefold()
        _, _, extension = filename.rpartition(".")
        if f".{extension}" in MEDIA_EXTENSIONS:
            return True
        content_type = (attachment.content_type or "").split(";", 1)[0].strip().lower()
        return content_type in VOICE_MESSAGE_CONTENT_TYPES


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(VoiceTools(bot))
