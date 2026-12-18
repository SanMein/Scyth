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

WELCOME_TEXT = (
    "# Частная Военная Компания «Military Special Forces – 043»\n\n"
    "Настоящим уведомляем: Вы идентифицированы системой Discord-сервера "
    "ЧВК «MSF-043» как **Незарегистрированный** участник. Доступ к основным "
    "каналам сервера для данной категории лиц ограничен.\n\n"
    "## Порядок регистрации в состав ЧВК «MSF-043»\n"
    "**1.** Ознакомьтесь с Регламентом ЧВК «MSF-043», являющимся основным "
    "сводом правил поведения и взаимодействия на сервере.\n"
    "> → <#1349365797515956229>\n\n"
    "**2.** Перейдите в канал тикет-системы и создайте тикет категории "
    "**«📝・Регистрация»**.\n"
    "> → <#1349365797658824716>\n\n"
    "**3.** Заполните регистрационную форму в строгом соответствии с "
    "инструкцией, размещённой в тикете. Отклонение от инструкции не "
    "допускается.\n\n"
    "**4.** Ожидайте решения уполномоченного лица. Повторная подача "
    "заявления без указания причин не предусмотрена.\n\n"
    "По завершении процедуры регистрации Вам будут присвоены роли, "
    "предоставляющие доступ к каналам сервера в объёме, соответствующем "
    "Вашему статусу.\n\n"
    "В случае возникновения технических или процедурных сложностей "
    "незамедлительно обратитесь к Операционным Директорам: "
    "<@1086319338371428372>, <@1496480145287151716>.\n\n"
    "*Нарушение установленного порядка регистрации либо игнорирование "
    "настоящих указаний влечёт блокировку доступа к серверу или отклонение "
    "регистрационной заявки.*"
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


def build_welcome_view() -> discord.ui.LayoutView:
    return build_layout(WELCOME_TEXT, WELCOME_THUMB_URL, WELCOME_ACCENT_COLOR)


def build_member_simple_log_view(member: discord.Member, joined: bool) -> discord.ui.LayoutView:
    if joined:
        text = f"{member.display_name} | {member.mention} присоединился к серверу."
        thumbnail = MEMBER_JOIN_THUMB_URL
    else:
        text = f"{member.display_name} | {member.mention} покинул сервер."
        thumbnail = MEMBER_LEAVE_THUMB_URL
    return build_layout(text, thumbnail, JOIN_LOG_ACCENT_COLOR)


def build_join_log_view(
    inviter: discord.User | discord.Member | None,
    member: discord.Member,
    invite_code: str,
    num_invites: int,
) -> discord.ui.LayoutView:
    inviter_name = inviter.display_name if inviter is not None else "Неизвестно"
    inviter_mention = inviter.mention if inviter is not None else "—"
    created_at = discord.utils.format_dt(member.created_at, "d")
    text = (
        f"> - {inviter_name} | {inviter_mention} пригласил на сервер "
        f"{member.display_name} | {member.mention} с помощью инвайта `{invite_code}`.\n\n"
        f"> - Аккаунт {member.display_name} | {member.mention} был создан {created_at}.\n\n"
        f"> - У {member.display_name} {num_invites} инвайтов."
    )
    account_age = (datetime.now(timezone.utc) - member.created_at).days
    if account_age < SUSPICIOUS_ACCOUNT_DAYS:
        text += f"\n\n> - ⚠ Подозрительный аккаунт был создан {humanize_age(member.created_at)} назад"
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

    async def _send_simple_member_log(self, member: discord.Member, joined: bool) -> None:
        for channel_id in (JOIN_LOG_CHANNEL_ID, AUDIT_LOG_CHANNEL_ID):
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

        await self._send_simple_member_log(member, joined=True)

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
            await member.send(view=build_welcome_view())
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
