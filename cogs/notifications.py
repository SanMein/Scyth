from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from utils.notification_payload import NotificationPayloadError, parse_notification_json

logger = logging.getLogger("scyth.notifications")

MAX_NOTIFICATION_JSON_BYTES = 1_000_000


class Notifications(commands.Cog, name="Уведомления"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="notify", description="Опубликовать служебное уведомление")
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.rename(channel="канал", message="текст", payload="файл")
    @app_commands.describe(
        channel="Канал, в который будет отправлено уведомление",
        message="Текст обычного уведомления",
        payload="JSON-файл сообщения Discord или Discohook",
    )
    async def notify(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        message: str | None = None,
        payload: discord.Attachment | None = None,
    ) -> None:
        if (message is None) == (payload is None):
            await interaction.response.send_message(
                "Укажите только один источник: текст сообщения или JSON-файл.",
                ephemeral=True,
            )
            return

        if message is not None and not message.strip():
            await interaction.response.send_message("Текст уведомления не должен быть пустым.", ephemeral=True)
            return
        if message is not None and len(message) > 2000:
            await interaction.response.send_message(
                "Текст обычного уведомления не должен превышать 2000 символов.",
                ephemeral=True,
            )
            return

        if payload is not None:
            if not payload.filename.casefold().endswith(".json"):
                await interaction.response.send_message("Прикрепите файл с расширением .json.", ephemeral=True)
                return
            if payload.size > MAX_NOTIFICATION_JSON_BYTES:
                await interaction.response.send_message(
                    "Размер JSON-файла не должен превышать 1 МБ.",
                    ephemeral=True,
                )
                return

        await interaction.response.defer(ephemeral=True, thinking=True)

        try:
            if payload is not None:
                raw = await payload.read()
                try:
                    decoded = raw.decode("utf-8-sig")
                except UnicodeDecodeError as exc:
                    raise NotificationPayloadError("Файл должен быть сохранён в кодировке UTF-8.") from exc

                parsed = parse_notification_json(decoded)
                if parsed.view is not None:
                    await channel.send(
                        view=parsed.view,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                else:
                    await channel.send(
                        content=parsed.content,
                        embeds=parsed.embeds,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
            else:
                await channel.send(
                    content=message.strip(),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
        except NotificationPayloadError as exc:
            await interaction.followup.send(f"Уведомление не отправлено: {exc}", ephemeral=True)
            return
        except discord.Forbidden:
            await interaction.followup.send(
                "У Scyth нет прав на отправку сообщений в выбранный канал. "
                "Проверьте разрешение «Отправлять сообщения» и доступ Scyth к выбранному каналу.",
                ephemeral=True,
            )
            return
        except discord.HTTPException:
            logger.exception("Не удалось отправить уведомление в канал %s", channel.id)
            await interaction.followup.send(
                "Discord отклонил сообщение. Проверьте структуру JSON и ограничения компонентов.",
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            f"Уведомление опубликовано в {channel.mention}.",
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Notifications(bot))
