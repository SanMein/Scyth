from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import discord


class NotificationPayloadError(ValueError):
    """Raised when a Discord/Discohook message payload cannot be represented safely."""


@dataclass(slots=True)
class ParsedNotification:
    content: str | None = None
    embeds: list[discord.Embed] | None = None
    view: discord.ui.LayoutView | None = None


def _as_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise NotificationPayloadError(f"Поле «{label}» должно быть объектом JSON.")
    return value


def _as_list(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise NotificationPayloadError(f"Поле «{label}» должно быть массивом.")
    return value


def _safe_url(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise NotificationPayloadError(f"В поле «{label}» отсутствует адрес.")
    parsed = urlparse(value)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        raise NotificationPayloadError(f"В поле «{label}» разрешены только HTTP- и HTTPS-адреса.")
    return value


def _parse_emoji(value: Any) -> discord.PartialEmoji | str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if not isinstance(value, dict):
        raise NotificationPayloadError("Поле emoji должно быть строкой или объектом.")
    name = value.get("name")
    emoji_id = value.get("id")
    if emoji_id:
        try:
            return discord.PartialEmoji(
                name=str(name or "emoji"),
                id=int(emoji_id),
                animated=bool(value.get("animated", False)),
            )
        except (TypeError, ValueError) as exc:
            raise NotificationPayloadError("Некорректный идентификатор пользовательского эмодзи.") from exc
    return str(name) if name else None


def _parse_button(data: dict[str, Any]) -> discord.ui.Button:
    style = data.get("style", 5)
    try:
        style = int(style)
    except (TypeError, ValueError) as exc:
        raise NotificationPayloadError("У кнопки указан некорректный стиль.") from exc

    if style != 5:
        raise NotificationPayloadError(
            "Поддерживаются только кнопки-ссылки. Кнопки с действиями требуют отдельной логики обработки."
        )

    url = _safe_url(data.get("url"), "url")
    label = data.get("label")
    if label is not None and not isinstance(label, str):
        raise NotificationPayloadError("Название кнопки должно быть текстом.")

    return discord.ui.Button(
        style=discord.ButtonStyle.link,
        label=label,
        url=url,
        emoji=_parse_emoji(data.get("emoji")),
        disabled=bool(data.get("disabled", False)),
    )


def _parse_component(value: Any) -> discord.ui.Item:
    data = _as_mapping(value, "component")
    try:
        component_type = int(data.get("type"))
    except (TypeError, ValueError) as exc:
        raise NotificationPayloadError("У компонента отсутствует корректный тип.") from exc

    if component_type == 17:
        container = discord.ui.Container(
            accent_color=data.get("accent_color"),
            spoiler=bool(data.get("spoiler", False)),
        )
        for child in _as_list(data.get("components", []), "components"):
            container.add_item(_parse_component(child))
        return container

    if component_type == 9:
        text_components = [
            _parse_component(item)
            for item in _as_list(data.get("components", []), "components")
        ]
        if not 1 <= len(text_components) <= 3 or not all(
            isinstance(item, discord.ui.TextDisplay) for item in text_components
        ):
            raise NotificationPayloadError("Секция должна содержать от одного до трёх текстовых блоков.")
        accessory = _parse_component(data.get("accessory"))
        if not isinstance(accessory, (discord.ui.Thumbnail, discord.ui.Button)):
            raise NotificationPayloadError("В секции допускается миниатюра или кнопка-ссылка.")
        return discord.ui.Section(*text_components, accessory=accessory)

    if component_type == 10:
        content = data.get("content")
        if not isinstance(content, str) or not content:
            raise NotificationPayloadError("Текстовый блок не должен быть пустым.")
        if len(content) > 4000:
            raise NotificationPayloadError("Один текстовый блок не может превышать 4000 символов.")
        return discord.ui.TextDisplay(content)

    if component_type == 11:
        media = _as_mapping(data.get("media"), "media")
        url = _safe_url(media.get("url"), "media.url")
        description = data.get("description")
        return discord.ui.Thumbnail(
            url,
            description=description if isinstance(description, str) else None,
            spoiler=bool(data.get("spoiler", False)),
        )

    if component_type == 1:
        buttons = [
            _parse_component(item)
            for item in _as_list(data.get("components", []), "components")
        ]
        if not 1 <= len(buttons) <= 5 or not all(
            isinstance(item, discord.ui.Button) for item in buttons
        ):
            raise NotificationPayloadError("Строка действий должна содержать от одной до пяти кнопок-ссылок.")
        return discord.ui.ActionRow(*buttons)

    if component_type == 2:
        return _parse_button(data)

    if component_type == 12:
        gallery_data = _as_list(data.get("items", []), "items")
        if not 1 <= len(gallery_data) <= 10:
            raise NotificationPayloadError("Галерея должна содержать от одного до десяти изображений.")
        gallery = discord.ui.MediaGallery()
        for item in gallery_data:
            item_data = _as_mapping(item, "gallery item")
            media = _as_mapping(item_data.get("media"), "media")
            gallery.add_item(
                media=_safe_url(media.get("url"), "media.url"),
                description=item_data.get("description"),
                spoiler=bool(item_data.get("spoiler", False)),
            )
        return gallery

    if component_type == 14:
        spacing_value = data.get("spacing", 1)
        spacing = (
            discord.SeparatorSpacing.large
            if spacing_value in (2, "2", "large")
            else discord.SeparatorSpacing.small
        )
        return discord.ui.Separator(
            visible=bool(data.get("divider", True)),
            spacing=spacing,
        )

    if component_type == 13:
        raise NotificationPayloadError(
            "Компонент файла не поддерживается: загрузите сам файл отдельно и используйте прямую ссылку."
        )

    raise NotificationPayloadError(f"Тип компонента {component_type} не поддерживается.")


def parse_notification_json(raw: str) -> ParsedNotification:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise NotificationPayloadError(
            f"Некорректный JSON: строка {exc.lineno}, столбец {exc.colno}."
        ) from exc

    payload = _as_mapping(payload, "корень")
    content = payload.get("content")
    if content is not None and not isinstance(content, str):
        raise NotificationPayloadError("Поле «content» должно быть текстом.")
    content = content.strip() if content else None

    attachments = payload.get("attachments") or []
    if not isinstance(attachments, list):
        raise NotificationPayloadError("Поле «attachments» должно быть массивом.")
    if attachments:
        raise NotificationPayloadError(
            "JSON содержит вложения, которых нет в загруженном файле. Используйте внешние HTTP(S)-ссылки."
        )

    components = payload.get("components") or []
    if not isinstance(components, list):
        raise NotificationPayloadError("Поле «components» должно быть массивом.")

    embeds_data = payload.get("embeds") or []
    if not isinstance(embeds_data, list):
        raise NotificationPayloadError("Поле «embeds» должно быть массивом.")
    if len(embeds_data) > 10:
        raise NotificationPayloadError("В одном сообщении допускается не более десяти embed-блоков.")

    if components:
        if embeds_data:
            raise NotificationPayloadError(
                "Discord Components V2 нельзя объединять с embed-блоками. "
                "Перенесите текст в компоненты TextDisplay и удалите поле «embeds»."
            )
        view = discord.ui.LayoutView(timeout=None)
        if content:
            if len(content) > 4000:
                raise NotificationPayloadError("Текст сообщения превышает 4000 символов.")
            view.add_item(discord.ui.TextDisplay(content))
        for component in components:
            view.add_item(_parse_component(component))
        if view.content_length() > 4000:
            raise NotificationPayloadError("Общий объём текста компонентов превышает 4000 символов.")
        return ParsedNotification(view=view)

    embeds: list[discord.Embed] = []
    for embed_data in embeds_data:
        try:
            embeds.append(discord.Embed.from_dict(_as_mapping(embed_data, "embed")))
        except (TypeError, ValueError) as exc:
            raise NotificationPayloadError(f"Не удалось обработать embed-блок: {exc}") from exc

    if content and len(content) > 2000:
        raise NotificationPayloadError("Текст обычного сообщения превышает 2000 символов.")
    if content is None and not embeds:
        raise NotificationPayloadError("JSON не содержит текста, embed-блоков или компонентов.")

    return ParsedNotification(content=content, embeds=embeds or None)
