from __future__ import annotations

import discord

from config import FOOTER_ICON


def _split_display_text(text: str, limit: int = 4000) -> list[str]:
    parts: list[str] = []
    remaining = text.strip() or "\u200b"
    while len(remaining) > limit:
        split_at = remaining.rfind("\n", 0, limit)
        if split_at < limit // 2:
            split_at = remaining.rfind(" ", 0, limit)
        if split_at < limit // 2:
            split_at = limit
        parts.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    if remaining:
        parts.append(remaining)
    return parts


def build_container(
    text: str,
    thumb_url: str | None = None,
    accent_color: int = 0x9B59B6,
    extra_items: list | None = None,
) -> discord.ui.LayoutView:
    view = discord.ui.LayoutView(timeout=None)
    container = discord.ui.Container(accent_color=discord.Colour(accent_color))
    thumbnail_url = thumb_url or FOOTER_ICON

    for part in _split_display_text(text):
        section = discord.ui.Section(
            discord.ui.TextDisplay(part),
            accessory=discord.ui.Thumbnail(thumbnail_url),
        )
        container.add_item(section)

    if extra_items:
        for item in extra_items:
            container.add_item(item)

    view.add_item(container)
    return view
