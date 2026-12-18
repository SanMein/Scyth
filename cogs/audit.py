from __future__ import annotations

import logging
from datetime import datetime, timezone

import discord
from discord.ext import commands

from config import AUDIT_LOG_CHANNEL_ID, FOOTER_ICON, FOOTER_TEXT

logger = logging.getLogger("scyth.audit")


def field_text(value: str, limit: int = 1024) -> str:
    normalized = value.strip()
    if not normalized:
        return "—"
    if len(normalized) > limit:
        return normalized[:limit - 1] + "…"
    return normalized


class Audit(commands.Cog, name="Аудит"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _send_audit_log(
        self,
        guild: discord.Guild,
        action: str,
        target: str,
        moderator: discord.User | discord.Member | None = None,
        changes: str | None = None,
        extra_info: str | None = None,
    ) -> None:
        channel = guild.get_channel(AUDIT_LOG_CHANNEL_ID)
        if not isinstance(channel, discord.TextChannel):
            return

        embed = discord.Embed(
            description=field_text(f"**{action}**", 4096),
            color=0x2B2D31,
            timestamp=datetime.now(timezone.utc),
        )
        if target:
            embed.add_field(name="Объект", value=field_text(f"`{target}`"), inline=False)
        if moderator is not None:
            embed.add_field(
                name="Модератор",
                value=f"{moderator.mention} ({moderator.id})",
                inline=True,
            )
        if changes:
            embed.add_field(name="Изменения", value=field_text(changes), inline=False)
        if extra_info:
            embed.add_field(name="Дополнительно", value=field_text(extra_info), inline=False)
        embed.set_footer(text=FOOTER_TEXT, icon_url=FOOTER_ICON)

        try:
            await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        except discord.Forbidden:
            logger.warning("Нет прав отправлять аудит-лог в канал %s", channel.id)
        except discord.HTTPException:
            logger.exception("Не удалось отправить аудит-лог в канал %s", channel.id)

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        await self._send_audit_log(
            channel.guild,
            "📁 Канал создан",
            f"{channel.name} ({channel.id})",
            self.bot.user,
        )

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await self._send_audit_log(
            channel.guild,
            "🗑️ Канал удалён",
            f"{channel.name} ({channel.id})",
            self.bot.user,
        )

    @commands.Cog.listener()
    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> None:
        changes = []
        if before.name != after.name:
            changes.append(f"**Название:** {before.name} → {after.name}")
        before_topic = getattr(before, "topic", None)
        after_topic = getattr(after, "topic", None)
        if before_topic != after_topic:
            changes.append(f"**Тема:** {before_topic or 'Нет'} → {after_topic or 'Нет'}")
        if changes:
            await self._send_audit_log(
                after.guild,
                "✏️ Канал изменён",
                f"{after.name} ({after.id})",
                self.bot.user,
                "\n".join(changes),
            )

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        content = message.content[:500] if message.content else "[Без текста/Вложение]"
        if message.attachments:
            attachment_lines = "\n".join(item.url for item in message.attachments)
            content = f"{content}\n{attachment_lines}"
        await self._send_audit_log(
            message.guild,
            "🗑️ Сообщение удалено",
            f"#{message.channel.name}",
            message.author,
            f"Автор: {message.author.mention}\n**Текст:**\n{content}",
        )

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if before.author.bot or before.guild is None or before.content == after.content:
            return
        await self._send_audit_log(
            before.guild,
            "✏️ Сообщение изменено",
            f"#{before.channel.name}",
            before.author,
            f"**До:**\n{before.content[:300]}\n**После:**\n{after.content[:300]}",
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Audit(bot))
