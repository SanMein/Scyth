from __future__ import annotations

import asyncio
import logging
import re
import uuid

import discord
from discord import app_commands
from discord.ext import commands

from config import ADMIN_ROLE_IDS, DIRECTOR_ROLE_IDS, FOOTER_ICON, MAX_DOCUMENT_UPLOAD_BYTES
from utils.containers import build_container
from utils import rag

logger = logging.getLogger("scyth.docs")


def is_admin(member: discord.Member | discord.User) -> bool:
    if getattr(member, "guild_permissions", None) and member.guild_permissions.administrator:
        return True
    roles = getattr(member, "roles", ())
    allowed = set(ADMIN_ROLE_IDS) | set(DIRECTOR_ROLE_IDS)
    return any(role.id in allowed for role in roles)


def validate_document_id(value: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9_-]{1,64}", value.strip().lower()))


async def read_document_input(
    content: str | None,
    file: discord.Attachment | None,
) -> str:
    text = content or ""
    if file is not None:
        if file.size > MAX_DOCUMENT_UPLOAD_BYTES:
            raise ValueError(f"Файл превышает установленный предел {MAX_DOCUMENT_UPLOAD_BYTES // (1024 * 1024)} МБ.")
        suffix = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        if suffix not in {"txt", "md", "json"}:
            raise ValueError("Поддерживаются только файлы .txt, .md и .json.")
        raw = await file.read()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Файл должен быть сохранён в кодировке UTF-8.") from exc
    if not text.strip():
        raise ValueError("Документ пустой.")
    return text


class ConfirmDeleteDocumentView(discord.ui.View):
    def __init__(self, owner_id: int, doc_id: str):
        super().__init__(timeout=60)
        self.owner_id = owner_id
        self.doc_id = doc_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Подтвердить удаление может только пользователь, запросивший операцию.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="Подтвердить удаление", style=discord.ButtonStyle.danger, emoji="🗑️")
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        removed = await asyncio.to_thread(rag.delete_document, self.doc_id)
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True
        if removed:
            await interaction.response.edit_message(
                content=f"Документ `{self.doc_id}` удалён. Удалено чанков: {removed}.",
                view=self,
            )
        else:
            await interaction.response.edit_message(
                content=f"Документ `{self.doc_id}` уже отсутствует в базе.",
                view=self,
            )
        self.stop()

    @discord.ui.button(label="Отмена", style=discord.ButtonStyle.secondary, emoji="✖️")
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True
        await interaction.response.edit_message(content="Удаление отменено.", view=self)
        self.stop()


class Docs(commands.Cog, name="Документы"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="doc-add", description="Добавить документ в базу знаний")
    @app_commands.describe(
        title="Отображаемое название документа",
        doc_id="Необязательный ID: латиница, цифры, дефис или подчёркивание",
        file="Файл .txt / .md / .json",
        content="Текст документа, если файл не прикреплён",
    )
    @app_commands.guild_only()
    async def doc_add(
        self,
        interaction: discord.Interaction,
        title: str,
        doc_id: str | None = None,
        file: discord.Attachment | None = None,
        content: str | None = None,
    ) -> None:
        if not is_admin(interaction.user):
            await interaction.response.send_message("Нет прав для изменения базы знаний.", ephemeral=True)
            return

        selected_id = (doc_id or uuid.uuid4().hex[:12]).strip().lower()
        if not validate_document_id(selected_id):
            await interaction.response.send_message(
                "ID должен содержать только латинские буквы, цифры, дефис и подчёркивание (до 64 символов).",
                ephemeral=True,
            )
            return
        if selected_id in rag.list_documents():
            await interaction.response.send_message(
                f"Документ `{selected_id}` уже существует. Используйте `/doc-update`.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        try:
            document_text = await read_document_input(content, file)
            chunks = await rag.add_document(
                doc_id=selected_id,
                title=title.strip(),
                content=document_text,
                source=f"uploaded by {interaction.user}",
            )
        except (ValueError, OSError, RuntimeError):
            logger.exception("Не удалось добавить документ %s", selected_id)
            await interaction.followup.send("Не удалось добавить документ. Проверьте файл и состояние базы знаний.", ephemeral=True)
            return

        await interaction.followup.send(
            f"Документ добавлен.\n"
            f"> **ID:** `{selected_id}`\n"
            f"> **Название:** {title}\n"
            f"> **Чанков:** {chunks}\n"
            f"> **Размер:** {len(document_text):,} символов",
            ephemeral=True,
        )

    @app_commands.command(name="doc-update", description="Обновить содержимое документа")
    @app_commands.describe(
        doc_id="ID документа (см. /doc-list)",
        file="Новый файл .txt / .md / .json",
        content="Или новый текст напрямую",
    )
    @app_commands.guild_only()
    async def doc_update(
        self,
        interaction: discord.Interaction,
        doc_id: str,
        file: discord.Attachment | None = None,
        content: str | None = None,
    ) -> None:
        if not is_admin(interaction.user):
            await interaction.response.send_message("Нет прав для изменения базы знаний.", ephemeral=True)
            return
        existing = rag.get_document(doc_id)
        if existing is None:
            await interaction.response.send_message(f"Документ `{doc_id}` не найден.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        try:
            document_text = await read_document_input(content, file)
            old_chunks, new_chunks = await rag.replace_document(
                doc_id=doc_id,
                title=existing.get("title", doc_id),
                content=document_text,
                source=f"updated by {interaction.user}",
            )
        except (ValueError, OSError, RuntimeError):
            logger.exception("Не удалось обновить документ %s", doc_id)
            await interaction.followup.send("Не удалось обновить документ. Исходная версия сохранена.", ephemeral=True)
            return

        await interaction.followup.send(
            f"Документ `{doc_id}` обновлён.\n"
            f"> Было чанков: {old_chunks}\n"
            f"> Стало чанков: {new_chunks}",
            ephemeral=True,
        )

    @app_commands.command(name="doc-list", description="Список документов в базе знаний")
    @app_commands.guild_only()
    async def doc_list(self, interaction: discord.Interaction) -> None:
        try:
            documents = rag.list_documents()
        except (OSError, RuntimeError):
            logger.exception("Не удалось прочитать базу знаний")
            await interaction.response.send_message("Не удалось прочитать базу знаний.", ephemeral=True)
            return
        if not documents:
            await interaction.response.send_message("База знаний пуста.", ephemeral=True)
            return

        lines = [f"# Документы в базе ({len(documents)})", ""]
        for doc_id, info in sorted(documents.items()):
            lines.append(f"• `{doc_id}` — **{info['title']}** · {info['chunks']} чанков")
        view = build_container("\n".join(lines), thumb_url=FOOTER_ICON, accent_color=0x3498DB)
        await interaction.response.send_message(view=view, ephemeral=True)

    @app_commands.command(name="doc-view", description="Показать содержимое документа")
    @app_commands.describe(doc_id="ID документа")
    @app_commands.guild_only()
    async def doc_view(self, interaction: discord.Interaction, doc_id: str) -> None:
        if not is_admin(interaction.user):
            await interaction.response.send_message("Нет прав для просмотра полного содержимого документов.", ephemeral=True)
            return
        try:
            document = rag.get_document(doc_id)
        except (OSError, RuntimeError):
            logger.exception("Не удалось прочитать документ %s", doc_id)
            await interaction.response.send_message("Не удалось прочитать документ.", ephemeral=True)
            return
        if document is None:
            await interaction.response.send_message("Документ не найден.", ephemeral=True)
            return

        chunks = document.get("chunks", [])
        preview = "\n\n---\n\n".join(chunks[:3])
        if len(preview) > 1800:
            preview = preview[:1800] + "…"
        text = (
            f"# {document.get('title', doc_id)}\n"
            f"> **ID:** `{doc_id}`\n"
            f"> **Чанков:** {len(chunks)}\n"
            f"> **Источник:** {document.get('source', '—')}\n\n"
            f"**Первые 3 чанка:**\n{preview}"
        )
        view = build_container(text, thumb_url=FOOTER_ICON, accent_color=0x3498DB)
        await interaction.response.send_message(view=view, ephemeral=True)

    @app_commands.command(name="doc-remove", description="Удалить документ из базы знаний")
    @app_commands.describe(doc_id="ID документа", confirm="Для немедленного удаления напишите ДА; иначе используйте кнопку подтверждения")
    @app_commands.guild_only()
    async def doc_remove(
        self,
        interaction: discord.Interaction,
        doc_id: str,
        confirm: str | None = None,
    ) -> None:
        if not is_admin(interaction.user):
            await interaction.response.send_message("Нет прав для удаления документов.", ephemeral=True)
            return
        if rag.get_document(doc_id) is None:
            await interaction.response.send_message("Документ не найден.", ephemeral=True)
            return
        if confirm is not None:
            if confirm.strip().upper() != "ДА":
                await interaction.response.send_message("Для удаления укажите `ДА` в поле confirm.", ephemeral=True)
                return
            removed = await asyncio.to_thread(rag.delete_document, doc_id)
            await interaction.response.send_message(
                f"Удалён документ `{doc_id}` ({removed} чанков).",
                ephemeral=True,
            )
            return

        view = ConfirmDeleteDocumentView(interaction.user.id, doc_id)
        await interaction.response.send_message(
            f"Подтвердите удаление документа `{doc_id}`. Операция необратима.",
            view=view,
            ephemeral=True,
        )

    @app_commands.command(name="doc-search", description="Поиск по базе знаний")
    @app_commands.describe(query="Поисковый запрос", top_k="Количество результатов (1–10)")
    @app_commands.guild_only()
    async def doc_search(
        self,
        interaction: discord.Interaction,
        query: str,
        top_k: app_commands.Range[int, 1, 10] = 5,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            hits = await rag.search(query, top_k=top_k)
        except (OSError, RuntimeError):
            logger.exception("Поиск по базе знаний завершился ошибкой")
            await interaction.followup.send("Не удалось выполнить поиск по базе знаний.", ephemeral=True)
            return
        if not hits:
            await interaction.followup.send("Ничего не найдено.", ephemeral=True)
            return

        lines = [f"# Результаты поиска ({len(hits)})", f"-# Запрос: {query}", ""]
        for index, hit in enumerate(hits, 1):
            excerpt = hit["text"][:250].replace("\n", " ")
            lines.append(f"**[{index}] {hit['title']}** (скор: {hit['score']})")
            lines.append(f"> {excerpt}…")
            lines.append("")
        view = build_container("\n".join(lines), thumb_url=FOOTER_ICON, accent_color=0x3498DB)
        await interaction.followup.send(view=view, ephemeral=True)

    @app_commands.command(name="doc-import", description="Импортировать сообщения канала в базу знаний")
    @app_commands.describe(
        channel="Канал для импорта",
        prefix="Префикс ID документа",
        limit="Количество последних сообщений (1–500)",
    )
    @app_commands.guild_only()
    async def doc_import(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        prefix: str,
        limit: app_commands.Range[int, 1, 500] = 100,
    ) -> None:
        if not is_admin(interaction.user):
            await interaction.response.send_message("Нет прав для импорта документов.", ephemeral=True)
            return
        normalized_prefix = prefix.strip().lower()
        if not validate_document_id(normalized_prefix):
            await interaction.response.send_message(
                "Префикс должен содержать латинские буквы, цифры, дефис и подчёркивание.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        added = 0
        async for message in channel.history(limit=limit):
            if not message.content or len(message.content) < 20:
                continue
            doc_id = f"{normalized_prefix}-{message.id}"
            title = f"{normalized_prefix} #{message.id} ({message.author.display_name})"
            await rag.add_document(
                doc_id=doc_id,
                title=title,
                content=message.content,
                source=f"#{channel.name}",
            )
            added += 1
        await interaction.followup.send(
            f"Импортировано {added} сообщений из {channel.mention}.",
            ephemeral=True,
        )

    @app_commands.command(name="doc-stats", description="Статистика базы знаний")
    @app_commands.guild_only()
    async def doc_stats(self, interaction: discord.Interaction) -> None:
        try:
            documents = rag.list_documents()
        except (OSError, RuntimeError):
            logger.exception("Не удалось получить статистику базы знаний")
            await interaction.response.send_message("Не удалось прочитать базу знаний.", ephemeral=True)
            return
        if not documents:
            await interaction.response.send_message("База знаний пуста.", ephemeral=True)
            return

        total_docs = len(documents)
        total_chunks = sum(document["chunks"] for document in documents.values())
        biggest = max(documents.items(), key=lambda item: item[1]["chunks"])
        smallest = min(documents.items(), key=lambda item: item[1]["chunks"])
        text = (
            f"# Статистика базы знаний\n\n"
            f"## Общее\n"
            f"> **Документов:** {total_docs}\n"
            f"> **Всего чанков:** {total_chunks}\n"
            f"> **Среднее чанков/документ:** {total_chunks / total_docs:.1f}\n\n"
            f"## Экстремумы\n"
            f"> **Самый большой:** `{biggest[0]}` — {biggest[1]['chunks']} чанков\n"
            f"> **Самый маленький:** `{smallest[0]}` — {smallest[1]['chunks']} чанков"
        )
        view = build_container(text, thumb_url=FOOTER_ICON, accent_color=0x2ECC71)
        await interaction.response.send_message(view=view, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Docs(bot))
