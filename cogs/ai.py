from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from config import (
    AI_CONTEXT_MESSAGES,
    AI_IGNORED_CHANNELS,
    FOOTER_ICON,
    GUILD_ID,
)
from utils.ai_client import ask
from utils.containers import build_container
from utils import rag

logger = logging.getLogger("scyth.ai")


class AI(commands.Cog, name="AI-ассистент"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _collect_history(
        self,
        channel: discord.abc.Messageable,
        limit: int = AI_CONTEXT_MESSAGES,
    ) -> list[dict[str, str]]:
        history: list[dict[str, str]] = []
        if not hasattr(channel, "history"):
            return history
        try:
            async for message in channel.history(limit=limit):
                if not message.content:
                    continue
                if self.bot.user is not None and message.author.id == self.bot.user.id:
                    continue
                role = "assistant" if message.author.bot else "user"
                content = f"{message.author.display_name}: {message.content}" if role == "user" else message.content
                history.append({"role": role, "content": content})
        except (discord.Forbidden, discord.HTTPException):
            logger.exception("Не удалось прочитать историю канала %s", getattr(channel, "id", "unknown"))
        history.reverse()
        return history

    async def _build_rag_context(self, question: str, top_k: int = 4, min_score: int = 5) -> str:
        try:
            hits = await rag.search(question, top_k=top_k)
        except (OSError, RuntimeError):
            logger.exception("Поиск по базе знаний завершился ошибкой")
            return ""
        hits = [hit for hit in hits if hit.get("score", 0) >= min_score]
        if not hits:
            return ""

        lines = ["Релевантные выдержки из документов ЧВК «MSF-043»:"]
        for index, hit in enumerate(hits, 1):
            lines.append(f"\n[{index}] Из документа «{hit['title']}»:")
            lines.append(hit["text"])
        return "\n".join(lines)

    async def _answer(self, question: str, channel: discord.abc.Messageable) -> str:
        history = await self._collect_history(channel)
        rag_context = await self._build_rag_context(question)
        if rag_context:
            full_question = (
                f"{rag_context}\n\n---\n\n"
                "На основании приведённых выдержек и общих знаний ответь на вопрос.\n"
                "Если в выдержках нет ответа — скажи, что информации в документах нет.\n\n"
                f"Вопрос: {question}"
            )
        else:
            full_question = question
        return await ask(full_question, history)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        if message.guild.id != GUILD_ID:
            return
        if self.bot.user is None or self.bot.user not in message.mentions:
            return
        if message.channel.id in AI_IGNORED_CHANNELS:
            return
        if (
            message.reference
            and isinstance(message.reference.resolved, discord.Message)
            and message.reference.resolved.author.id == self.bot.user.id
        ):
            return

        question = message.content
        question = question.replace(f"<@{self.bot.user.id}>", "").replace(f"<@!{self.bot.user.id}>", "")
        question = question.strip() or "О чём запрос?"

        async with message.channel.typing():
            answer = await self._answer(question, message.channel)

        text = f"# Ответ\n-# Запрос от {message.author.mention}\n\n{answer}"
        view = build_container(text, thumb_url=FOOTER_ICON, accent_color=0x3498DB)
        try:
            await message.reply(
                view=view,
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.Forbidden:
            logger.warning("Нет прав ответить в канале %s", message.channel.id)
        except discord.HTTPException:
            logger.exception("Не удалось отправить AI-ответ в канал %s", message.channel.id)

    @app_commands.command(name="ask", description="Задать вопрос AI-ассистенту")
    @app_commands.describe(question="Текст вопроса")
    @app_commands.guild_only()
    async def ask_cmd(self, interaction: discord.Interaction, question: str) -> None:
        await interaction.response.defer(thinking=True)
        answer = await self._answer(question, interaction.channel)
        text = (
            f"# Ответ\n"
            f"-# Запрос от {interaction.user.mention}\n\n"
            f"**Вопрос:** {question}\n\n"
            f"**Ответ:** {answer}"
        )
        view = build_container(text, thumb_url=FOOTER_ICON, accent_color=0x3498DB)
        await interaction.followup.send(view=view, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="ai-reset", description="Сбросить контекст диалога в этом канале")
    @app_commands.guild_only()
    async def ai_reset(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            f"Контекст будет собран заново из последних {AI_CONTEXT_MESSAGES} сообщений канала.",
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AI(bot))
