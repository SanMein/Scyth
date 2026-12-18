from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

import discord
from discord.ext import commands

from config import (
    AUDIT_LOG_CHANNEL_ID,
    GUILD_ID,
    JOIN_LOG_ACCENT_COLOR,
    JOIN_LOG_CHANNEL_ID,
    JOIN_LOG_THUMB_URL,
    MEMBER_JOIN_THUMB_URL,
    MEMBER_LEAVE_THUMB_URL,
    ON_JOIN_ROLE_IDS,
    SUSPICIOUS_ACCOUNT_DAYS,
    WELCOME_ACCENT_COLOR,
    WELCOME_THUMB_URL,
)
from utils.time_utils import humanize_age

logger = logging.getLogger("scyth.utility")

def build_welcome_text(member: discord.Member) -> str:
    return (
        "# Регистрация на сервере ЧВК «MSF-043»\n\n"
        f"Здравствуйте, **{member.display_name}**. Вы присоединились к Discord-серверу "
        "ЧВК «Military Special Forces — 043». До завершения регистрации доступ "
        "к основным каналам ограничен.\n\n"
        "## Порядок регистрации\n"
        "**1.** Ознакомьтесь с документом «Регламент ЧВК „MSF-043“».\n"
        "> <#1349365797515956229>\n\n"
        "**2.** Создайте тикет категории «Регистрация».\n"
        "> <#1349365797658824716>\n\n"
        "**3.** Заполните регистрационную форму по инструкции, размещённой в тикете.\n\n"
        "**4.** Дождитесь решения уполномоченного сотрудника. Повторную заявку "
        "подавайте только после устранения причин отказа или по запросу администрации.\n\n"
        "После одобрения заявки вам назначат роли, соответствующие вашему статусу. "
        "Они откроют доступ к предусмотренным для вас каналам.\n\n"
        "По вопросам регистрации обратитесь к Операционным директорам: "
        "<@1086319338371428372>, <@1496480145287151716>."
    )


def build_layout(text: str, thumbnail: str, accent_color: int) -> discord.ui.LayoutView:
    view = discord.ui.LayoutView(timeout=None)
    container = discord.ui.Container(accent_color=discord.Colour(accent_color))
    section = discord.ui.Section(
        discord.ui.TextDisplay(text),
        accessory=discord.ui.Thumbnail(thumbnail),
    )
    container.add_item(section)
    view.add_item(container)
    return view


def build_welcome_view(member: discord.Member) -> discord.ui.LayoutView:
    return build_layout(build_welcome_text(member), WELCOME_THUMB_URL, WELCOME_ACCENT_COLOR)


def build_member_simple_log_view(member: discord.Member, joined: bool) -> discord.ui.LayoutView:
    event_title = "Участник присоединился к серверу" if joined else "Участник покинул сервер"
    thumbnail = MEMBER_JOIN_THUMB_URL if joined else MEMBER_LEAVE_THUMB_URL
    account_created = discord.utils.format_dt(member.created_at, "F")
    text = (
        f"# {event_title}\n\n"
        f"**Участник:** {member.display_name} | {member.mention}\n"
        f"**ID:** `{member.id}`\n"
        f"**Время события:** {discord.utils.format_dt(datetime.now(timezone.utc), 'F')}\n"
        f"**Учётная запись создана:** {account_created}"
    )
    if joined and member.joined_at is not None:
        text += f"\n**Присоединение:** {discord.utils.format_dt(member.joined_at, 'F')}"
    return build_layout(text, thumbnail, JOIN_LOG_ACCENT_COLOR)


def build_join_log_view(
    inviter: discord.User | discord.Member | None,
    member: discord.Member,
    invite_code: str,
    num_invites: int,
) -> discord.ui.LayoutView:
    inviter_name = inviter.display_name if inviter is not None else "Не установлен"
    inviter_mention = inviter.mention if inviter is not None else "—"
    created_at = discord.utils.format_dt(member.created_at, "F")
    text = (
        "# Сведения о вступлении участника\n\n"
        f"**Участник:** {member.display_name} | {member.mention}\n"
        f"**ID:** `{member.id}`\n"
        f"**Пригласивший:** {inviter_name} | {inviter_mention}\n"
        f"**Код приглашения:** `{invite_code}`\n"
        f"**Использований приглашения:** {num_invites}\n"
        f"**Учётная запись создана:** {created_at}"
    )
    account_age = (datetime.now(timezone.utc) - member.created_at).days
    if account_age < SUSPICIOUS_ACCOUNT_DAYS:
        text += (
            f"\n\n**Проверка возраста аккаунта:** создан {humanize_age(member.created_at)} назад. "
            f"Порог проверки — {SUSPICIOUS_ACCOUNT_DAYS} дней."
        )
    return build_layout(text, JOIN_LOG_THUMB_URL, JOIN_LOG_ACCENT_COLOR)


class Utility(commands.Cog, name="Утилиты"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._invite_cache: dict[int, dict[str, discord.Invite]] = {}
        self._invite_lock = asyncio.Lock()

    async def _refresh_invites(self, guild: discord.Guild) -> None:
        try:
            invites = await guild.invites()
        except discord.Forbidden:
            logger.warning("Нет прав на просмотр инвайтов сервера %s", guild.id)
            return
        except discord.HTTPException:
            logger.exception("Ошибка получения инвайтов сервера %s", guild.id)
            return
        self._invite_cache[guild.id] = {invite.code: invite for invite in invites}

    async def _find_used_invite(self, member: discord.Member) -> discord.Invite | None:
        guild = member.guild
        async with self._invite_lock:
            previous = self._invite_cache.get(guild.id, {})
            try:
                current = await guild.invites()
            except discord.Forbidden:
                logger.warning("Нет прав определить использованный инвайт на сервере %s", guild.id)
                return None
            except discord.HTTPException:
                logger.exception("Не удалось получить инвайты сервера %s", guild.id)
                return None

            used: discord.Invite | None = None
            for invite in current:
                old_invite = previous.get(invite.code)
                if old_invite is None:
                    if (invite.uses or 0) >= 1 and used is None:
                        used = invite
                    continue
                if (invite.uses or 0) > (old_invite.uses or 0):
                    used = invite
                    break

            self._invite_cache[guild.id] = {invite.code: invite for invite in current}
            return used

    async def _count_user_invites(self, guild: discord.Guild, user_id: int) -> int:
        try:
            invites = await guild.invites()
        except discord.Forbidden:
            return 0
        except discord.HTTPException:
            logger.exception("Не удалось подсчитать инвайты пользователя %s", user_id)
            return 0
        return sum(
            (invite.uses or 0)
            for invite in invites
            if invite.inviter is not None and invite.inviter.id == user_id
        )

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        for guild in self.bot.guilds:
            await self._refresh_invites(guild)
        logger.info("Кеш инвайтов инициализирован.")

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite) -> None:
        if invite.guild is not None:
            self._invite_cache.setdefault(invite.guild.id, {})[invite.code] = invite

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite) -> None:
        if invite.guild is not None:
            self._invite_cache.get(invite.guild.id, {}).pop(invite.code, None)

    async def _send_simple_member_log(
        self,
        member: discord.Member,
        joined: bool,
        channel_ids: tuple[int, ...] = (JOIN_LOG_CHANNEL_ID, AUDIT_LOG_CHANNEL_ID),
    ) -> None:
        for channel_id in channel_ids:
            channel = self.bot.get_channel(channel_id)
            if not isinstance(channel, discord.TextChannel):
                logger.warning("Канал %s не найден — member-лог пропущен.", channel_id)
                continue
            try:
                await channel.send(
                    view=build_member_simple_log_view(member, joined),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                logger.exception("Ошибка отправки member-лога в канал %s", channel_id)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.guild.id != GUILD_ID:
            return

        used_invite = await self._find_used_invite(member)
        inviter = used_invite.inviter if used_invite is not None else None
        invite_code = used_invite.code if used_invite is not None else "—"

        roles_to_add = [
            role
            for role_id in ON_JOIN_ROLE_IDS
            if (role := member.guild.get_role(role_id)) is not None and role not in member.roles
        ]
        if roles_to_add:
            try:
                await member.add_roles(*roles_to_add, reason="Автовыдача при присоединении")
                logger.info("Роли выданы %s (%s): %s", member, member.id, [role.id for role in roles_to_add])
            except (discord.Forbidden, discord.HTTPException):
                logger.exception("Не удалось выдать роли участнику %s", member.id)

        try:
            await member.edit(nick="・", reason="Автосмена ника при присоединении")
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Не удалось изменить ник участника %s", member.id)

        await self._send_simple_member_log(member, joined=True, channel_ids=(AUDIT_LOG_CHANNEL_ID,))

        invite_count = await self._count_user_invites(member.guild, inviter.id) if inviter is not None else 0
        join_channel = self.bot.get_channel(JOIN_LOG_CHANNEL_ID)
        if isinstance(join_channel, discord.TextChannel):
            try:
                await join_channel.send(
                    view=build_join_log_view(inviter, member, invite_code, invite_count),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                logger.exception("Ошибка детального join-лога для участника %s", member.id)

        try:
            await member.send(view=build_welcome_view(member), allowed_mentions=discord.AllowedMentions.none())
        except discord.Forbidden:
            logger.info("ЛС участника %s закрыты — приветствие не отправлено.", member.id)
        except discord.HTTPException:
            logger.exception("Ошибка приветствия для участника %s", member.id)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if member.guild.id != GUILD_ID:
            return
        await self._send_simple_member_log(member, joined=False)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Utility(bot))
