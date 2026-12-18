from __future__ import annotations

from datetime import datetime, timezone

import discord

from config import FOOTER_ICON, FOOTER_TEXT


def create_embed(description: str, color: int = 0xFF0000) -> discord.Embed:
    embed = discord.Embed(description=description, color=color, timestamp=datetime.now(timezone.utc))
    embed.set_footer(text=FOOTER_TEXT, icon_url=FOOTER_ICON)
    return embed
