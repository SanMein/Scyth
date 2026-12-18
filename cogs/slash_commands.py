from __future__ import annotations

import logging
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Iterator

import discord
from discord import app_commands
from discord.ext import commands, tasks

from config import (
    AUDIT_LOG_CHANNEL_ID,
    CLEANUP_LOG_CHANNEL_ID,
    FOOTER_ICON,
    GUILD_ID,
)
from utils import reminders as reminders_db
from utils.containers import build_container
from utils.time_utils import format_delta, parse_remind_time

logger = logging.getLogger("scyth.slash_commands")


def iter_leaf_commands(
    commands_list: list[app_commands.Command | app_commands.Group],
    prefix: str = "",
) -> Iterator[tuple[str, app_commands.Command]]:
    for command in commands_list:
        command_path = f"{prefix} {command.name}".strip()
        if isinstance(command, app_commands.Group):
            yield from iter_leaf_commands(command.commands, command_path)
        else:
            yield command_path, command


class SlashCommands(commands.Cog, name="Слэш-команды"):
    remind_group = app_commands.Group(name="remind", description="Управление напоминаниями")

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        self._reminder_loop.start()

    def cog_unload(self) -> None:
        self._reminder_loop.cancel()

    @app_commands.command(name="ping", description="Проверить задержку бота")
    @app_commands.guild_only()
    async def ping(self, interaction: discord.Interaction) -> None:
        latency_ms = round(self.bot.latency * 1000)
        status = "🟢 Онлайн" if latency_ms < 200 else ("🟡 Замедлен" if latency_ms < 500 else "🔴 Высокая")
        text = f"# 🏓 Pong!\n> **Задержка:** `{latency_ms} мс`\n> **Статус:** {status}"
        view = build_container(text, thumb_url=FOOTER_ICON, accent_color=0x2ECC71)
        await interaction.response.send_message(view=view)

    @app_commands.command(name="help", description="Список всех команд")
    @app_commands.guild_only()
    async def help_cmd(self, interaction: discord.Interaction) -> None:
        guild = discord.Object(id=GUILD_ID)
        tree_commands = self.bot.tree.get_commands(guild=guild)
        grouped: dict[str, list[str]] = {}
        for command_path, command in iter_leaf_commands(tree_commands):
            binding = getattr(command, "binding", None)
            cog_name = getattr(binding, "__cog_name__", None) or "Прочее"
            grouped.setdefault(cog_name, []).append(
                f"`/{command_path}` — {command.description}"
            )

        lines = [
            "# 📚 Команды Скифа",
            "-# Slash-команды Discord-сервера ЧВК «MSF-043»",
            "",
        ]
        for cog_name in sorted(grouped):
            lines.append(f"## {cog_name}")
            lines.extend(sorted(grouped[cog_name]))
            lines.append("")
        lines.append("*Все команды доступны только на этом сервере.*")
        view = build_container("\n".join(lines), thumb_url=FOOTER_ICON, accent_color=0x3498DB)
        await interaction.response.send_message(view=view, ephemeral=True)

    @app_commands.command(name="stats", description="Статистика Discord-сервера")
    @app_commands.guild_only()
    async def stats(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("Команда доступна только на сервере.", ephemeral=True)
            return

        members = guild.members
        humans = [member for member in members if not member.bot]
        bots = [member for member in members if member.bot]
        online = [member for member in members if member.status != discord.Status.offline]
        idle = [member for member in members if member.status == discord.Status.idle]
        dnd = [member for member in members if member.status == discord.Status.dnd]
        owner = guild.owner.mention if guild.owner is not None else f"<@{guild.owner_id}>"

        if guild.premium_subscribers:
            first_booster = min(
                guild.premium_subscribers,
                key=lambda member: member.premium_since or datetime.now(timezone.utc),
            )
            boost_since = (
                discord.utils.format_dt(first_booster.premium_since, "R")
                if first_booster.premium_since
                else "—"
            )
        else:
            boost_since = "—"

        role_counts: Counter[discord.Role] = Counter(
            role
            for member in members
            for role in member.roles
            if not role.is_default()
        )
        top_roles = sorted(role_counts.items(), key=lambda item: item[1], reverse=True)[:3]
        top_roles_text = "\n".join(f"> • {role.mention} — {amount}" for role, amount in top_roles) or "> —"

        text_channels = len(guild.text_channels)
        voice_channels = len(guild.voice_channels)
        categories = len(guild.categories)
        forum_channels = len(guild.forums)
        emoji_limit = guild.emoji_limit
        sticker_limit = guild.sticker_limit
        created = discord.utils.format_dt(guild.created_at, "D")
        green_online = max(0, len(online) - len(idle) - len(dnd))

        text = (
            f"# Частная Военная Компания «Military Special Forces — 043»\n"
            f"-# статистика Discord-сервера\n\n"
            f"## 📌 Основное\n"
            f"> **Название:** {guild.name}\n"
            f"> **ID:** `{guild.id}`\n"
            f"> **Владелец:** {owner}\n"
            f"> **Создан:** {created}\n\n"
            f"## 👥 Участники\n"
            f"> **Всего в кеше:** {len(members)}\n"
            f"> **Людей:** {len(humans)}\n"
            f"> **Ботов:** {len(bots)}\n"
            f"> **Онлайн:** {len(online)} (🟢 {green_online} | 🌙 {len(idle)} | ⛔ {len(dnd)})\n\n"
            f"## 💬 Каналы\n"
            f"> **Текстовых:** {text_channels}\n"
            f"> **Голосовых:** {voice_channels}\n"
            f"> **Форумов:** {forum_channels}\n"
            f"> **Категорий:** {categories}\n\n"
            f"## 🎭 Контент\n"
            f"> **Ролей:** {len(guild.roles)}\n"
            f"> **Эмодзи:** {len(guild.emojis)}/{emoji_limit}\n"
            f"> **Стикеров:** {len(guild.stickers)}/{sticker_limit}\n\n"
            f"## 🏆 Топ-3 роли по составу\n"
            f"{top_roles_text}\n\n"
            f"## 🚀 Бустеры\n"
            f"> **Уровень:** {guild.premium_tier}\n"
            f"> **Бустеров:** {guild.premium_subscription_count or 0}\n"
            f"> **Первый буст:** {boost_since}\n"
        )

        gallery = discord.ui.MediaGallery(
            discord.ui.MediaGalleryItem("https://i.imgur.com/9kKUxJZ.jpeg"),
            discord.ui.MediaGalleryItem("https://i.imgur.com/VPlclnJ.jpeg"),
        )
        view = build_container(
            text,
            thumb_url="https://i.imgur.com/m62M7hK.png",
            accent_color=0x9B59B6,
            extra_items=[gallery],
        )
        await interaction.response.send_message(view=view)

    @app_commands.command(name="cleanup", description="Удалить N сообщений в текущем канале (1–1000)")
    @app_commands.describe(amount="Количество сообщений для удаления (1–1000)")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_messages=True)
    async def cleanup(
        self,
        interaction: discord.Interaction,
        amount: app_commands.Range[int, 1, 1000],
    ) -> None:
        channel = interaction.channel
        if not isinstance(channel, discord.abc.Messageable):
            await interaction.response.send_message(
                "В выбранном канале отсутствует текстовый чат.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        try:
            deleted = await channel.purge(limit=amount)
        except discord.Forbidden:
            await interaction.followup.send("Боту не хватает прав на удаление сообщений.", ephemeral=True)
            return
        except discord.HTTPException:
            logger.exception("Ошибка очистки канала %s", channel.id)
            await interaction.followup.send("Не удалось выполнить очистку канала.", ephemeral=True)
            return

        count = len(deleted)
        text = (
            "# Очистка чата\n"
            f"> **Модератор:** {interaction.user.mention}\n"
            f"> **Канал:** <#{interaction.channel_id}>\n"
            f"> **Количество сообщений:** {count}"
        )
        for channel_id in (CLEANUP_LOG_CHANNEL_ID, AUDIT_LOG_CHANNEL_ID):
            log_channel = self.bot.get_channel(channel_id)
            if not isinstance(log_channel, discord.TextChannel):
                continue
            try:
                view = build_container(
                    text,
                    thumb_url="https://i.imgur.com/j1ubPNG.png",
                    accent_color=0x9B59B6,
                )
                await log_channel.send(
                    view=view,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                logger.exception("Ошибка отправки лога очистки в канал %s", channel_id)

        await interaction.followup.send(f"Удалено **{count}** сообщений.", ephemeral=True)

    @remind_group.command(name="add", description="Установить напоминание")
    @app_commands.describe(
        time="30s / 5m / 2h / 1d / 1w или unix timestamp",
        text="Текст напоминания",
    )
    @app_commands.guild_only()
    async def remind_add(self, interaction: discord.Interaction, time: str, text: str) -> None:
        delta, error = parse_remind_time(time)
        if error:
            await interaction.response.send_message(error, ephemeral=True)
            return
        if delta is None or delta.total_seconds() <= 0:
            await interaction.response.send_message("Укажите время в будущем.", ephemeral=True)
            return
        if delta.total_seconds() > 30 * 86400:
            await interaction.response.send_message("Максимальный срок — 30 дней.", ephemeral=True)
            return

        fire_at = datetime.now(timezone.utc) + delta
        reminder_id = uuid.uuid4().hex[:8]
        try:
            await reminders_db.add_reminder(
                reminder_id=reminder_id,
                user_id=interaction.user.id,
                channel_id=interaction.channel_id,
                guild_id=interaction.guild_id or 0,
                fire_at=fire_at,
                text=text,
            )
        except (OSError, RuntimeError):
            logger.exception("Не удалось сохранить напоминание")
            await interaction.response.send_message("Не удалось сохранить напоминание.", ephemeral=True)
            return

        human = format_delta(delta)
        timestamp = discord.utils.format_dt(fire_at, "f")
        await interaction.response.send_message(
            f"Напоминание `{reminder_id}` установлено на {timestamp} (через **{human}**).",
            ephemeral=True,
        )

    @remind_group.command(name="list", description="Список ваших напоминаний")
    @app_commands.guild_only()
    async def remind_list(self, interaction: discord.Interaction) -> None:
        try:
            user_reminders = await reminders_db.get_user_reminders(interaction.user.id)
        except (OSError, RuntimeError):
            logger.exception("Не удалось прочитать напоминания пользователя %s", interaction.user.id)
            await interaction.response.send_message("Не удалось прочитать напоминания.", ephemeral=True)
            return
        if not user_reminders:
            await interaction.response.send_message("У вас нет активных напоминаний.", ephemeral=True)
            return

        lines = ["# 📋 Ваши напоминания", ""]
        for reminder_id, reminder in sorted(user_reminders.items()):
            fire_at = datetime.fromisoformat(reminder["fire_at"])
            timestamp = discord.utils.format_dt(fire_at, "f")
            lines.append(f"`{reminder_id}` — {timestamp}")
            lines.append(f"> {reminder['text'][:80]}")
            lines.append("")
        view = build_container("\n".join(lines), thumb_url=FOOTER_ICON, accent_color=0x3498DB)
        await interaction.response.send_message(view=view, ephemeral=True)

    @remind_group.command(name="cancel", description="Отменить напоминание по ID")
    @app_commands.describe(reminder_id="ID напоминания (из /remind list)")
    @app_commands.guild_only()
    async def remind_cancel(self, interaction: discord.Interaction, reminder_id: str) -> None:
        try:
            user_reminders = await reminders_db.get_user_reminders(interaction.user.id)
            if reminder_id not in user_reminders:
                await interaction.response.send_message(
                    "Напоминание не найдено или не принадлежит вам.",
                    ephemeral=True,
                )
                return
            await reminders_db.remove_reminder(reminder_id)
        except (OSError, RuntimeError):
            logger.exception("Не удалось отменить напоминание %s", reminder_id)
            await interaction.response.send_message("Не удалось отменить напоминание.", ephemeral=True)
            return
        await interaction.response.send_message(f"Напоминание `{reminder_id}` отменено.", ephemeral=True)

    @tasks.loop(seconds=30)
    async def _reminder_loop(self) -> None:
        try:
            data = await reminders_db.load_reminders()
        except (OSError, RuntimeError):
            logger.exception("Ошибка чтения хранилища напоминаний")
            return

        now = datetime.now(timezone.utc)
        due: list[str] = []
        for reminder_id, reminder in data.items():
            try:
                fire_at = datetime.fromisoformat(reminder["fire_at"])
                if fire_at.tzinfo is None:
                    fire_at = fire_at.replace(tzinfo=timezone.utc)
            except (KeyError, TypeError, ValueError):
                due.append(reminder_id)
                continue
            if fire_at <= now:
                due.append(reminder_id)

        for reminder_id in due:
            try:
                reminder = await reminders_db.remove_reminder(reminder_id)
            except (OSError, RuntimeError):
                logger.exception("Не удалось получить напоминание %s для отправки", reminder_id)
                continue
            if reminder is not None:
                await self._fire_reminder(reminder_id, reminder)

    @_reminder_loop.before_loop
    async def _before_reminder_loop(self) -> None:
        await self.bot.wait_until_ready()

    async def _fire_reminder(self, reminder_id: str, reminder: dict) -> None:
        user_id = int(reminder.get("user_id", 0))
        channel_id = int(reminder.get("channel_id", 0))
        text = str(reminder.get("text", ""))
        timestamp = discord.utils.format_dt(datetime.now(timezone.utc), "T")
        body = f"# Напоминание\n> **Время:** {timestamp}\n<@{user_id}>. {text}"

        channel = self.bot.get_channel(channel_id)
        if channel is not None:
            try:
                await channel.send(
                    view=build_container(
                        body,
                        thumb_url="https://i.imgur.com/j1ubPNG.png",
                        accent_color=0x9B59B6,
                    ),
                    allowed_mentions=discord.AllowedMentions(users=True),
                )
                return
            except discord.HTTPException:
                logger.exception("Не удалось отправить напоминание в исходный канал %s", channel_id)

        try:
            user = await self.bot.fetch_user(user_id)
            await user.send(
                view=build_container(
                    body,
                    thumb_url="https://i.imgur.com/j1ubPNG.png",
                    accent_color=0x9B59B6,
                ),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Не удалось отправить напоминание пользователю %s", user_id)

    async def cog_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if isinstance(error, app_commands.MissingPermissions):
            message = "У вас нет прав для этой команды."
        elif isinstance(error, app_commands.CommandOnCooldown):
            message = f"Повторите через {error.retry_after:.1f} сек."
        else:
            logger.error(
                "Ошибка slash-команды",
                exc_info=(type(error), error, error.__traceback__),
            )
            message = "Произошла ошибка. Сообщите администрации."

        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.HTTPException:
            logger.exception("Не удалось отправить сообщение об ошибке slash-команды")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SlashCommands(bot))
