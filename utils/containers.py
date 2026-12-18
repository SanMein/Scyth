# utils/containers.py — билдеры Components V2
import discord

from config import FOOTER_ICON


def build_container(
    text: str,
    thumb_url: str | None = None,
    accent_color: int = 0x9B59B6,
    extra_items: list | None = None,
) -> discord.ui.LayoutView:
    """
    Собирает LayoutView с одним Section (TextDisplay + Thumbnail)
    и опциональными доп. элементами.

    ВАЖНО: LayoutView одноразовый. Для каждой отправки создавай новый экземпляр.
    ВАЖНО: Section требует обязательный accessory. Если thumb_url не задан —
           используется FOOTER_ICON по умолчанию.
    """
    view = discord.ui.LayoutView(timeout=None)
    container = discord.ui.Container(accent_color=discord.Colour(accent_color))

    # Section требует accessory — если URL не задан, берём дефолтный
    section = discord.ui.Section(
        discord.ui.TextDisplay(text),
        accessory=discord.ui.Thumbnail(thumb_url or FOOTER_ICON),
    )

    container.add_item(section)

    if extra_items:
        for item in extra_items:
            container.add_item(item)

    view.add_item(container)
    return view