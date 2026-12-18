from __future__ import annotations

import unittest

import discord

from utils.notification_payload import NotificationPayloadError, parse_notification_json


class NotificationPayloadTests(unittest.TestCase):
    def test_parses_discohook_components_v2_payload(self) -> None:
        raw = """{
            "content": "",
            "embeds": [],
            "attachments": [],
            "webhook_id": "1522622057614016654",
            "components": [{
                "type": 17,
                "accent_color": 10181046,
                "components": [
                    {
                        "type": 9,
                        "components": [{"type": 10, "content": "# Служебное сообщение"}],
                        "accessory": {
                            "type": 11,
                            "media": {"url": "https://i.imgur.com/f5TVI4f.png"}
                        }
                    },
                    {
                        "type": 1,
                        "components": [{
                            "type": 2,
                            "style": 5,
                            "label": "Онлайн документ",
                            "url": "https://example.com/document",
                            "emoji": {"id": "1548159931226656808", "name": "GDocs"}
                        }]
                    }
                ]
            }]
        }"""

        parsed = parse_notification_json(raw)

        self.assertIsInstance(parsed.view, discord.ui.LayoutView)
        self.assertIsNone(parsed.content)
        self.assertIsNone(parsed.embeds)
        container = parsed.view.children[0]
        self.assertIsInstance(container, discord.ui.Container)
        self.assertEqual(len(container.children), 2)
        section = container.children[0]
        self.assertIsInstance(section, discord.ui.Section)
        self.assertIsInstance(section.accessory, discord.ui.Thumbnail)
        action_row = container.children[1]
        self.assertIsInstance(action_row, discord.ui.ActionRow)
        self.assertEqual(action_row.children[0].url, "https://example.com/document")

    def test_parses_plain_text_payload(self) -> None:
        parsed = parse_notification_json('{"content":"Проверка уведомлений","embeds":[],"components":[]}')

        self.assertEqual(parsed.content, "Проверка уведомлений")
        self.assertIsNone(parsed.view)

    def test_rejects_non_link_buttons(self) -> None:
        raw = '{"components":[{"type":1,"components":[{"type":2,"style":1,"label":"Нажать","custom_id":"x"}]}]}'

        with self.assertRaisesRegex(NotificationPayloadError, "кнопки-ссылки"):
            parse_notification_json(raw)

    def test_rejects_embeds_combined_with_components_v2(self) -> None:
        raw = '{"content":"","embeds":[{"title":"Тест"}],"components":[{"type":17,"components":[]}]}'

        with self.assertRaisesRegex(NotificationPayloadError, "нельзя объединять"):
            parse_notification_json(raw)

    def test_rejects_attachments_without_uploads(self) -> None:
        raw = '{"content":"","attachments":[{"id":"1","filename":"image.png"}]}'

        with self.assertRaisesRegex(NotificationPayloadError, "вложения"):
            parse_notification_json(raw)


if __name__ == "__main__":
    unittest.main()
