from __future__ import annotations

import unittest

import discord
from discord.ext import commands

from config import INITIAL_COGS


class ExtensionRegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_all_extensions_load_without_duplicate_slash_commands(self) -> None:
        intents = discord.Intents.none()
        bot = commands.Bot(command_prefix="!", intents=intents)
        try:
            for extension in INITIAL_COGS:
                await bot.load_extension(extension)

            commands_list = bot.tree.get_commands()
            command_names = [command.name for command in commands_list]
            self.assertEqual(len(command_names), len(set(command_names)))

            self.assertIn("ask", command_names)
            self.assertIn("doc-add", command_names)
            self.assertIn("doc-list", command_names)
            self.assertIn("doc-remove", command_names)
            self.assertIn("ping", command_names)
            self.assertIn("stats", command_names)
            self.assertIn("cleanup", command_names)
            self.assertIn("notify", command_names)
            self.assertIn("remind", command_names)
        finally:
            for cog_name in list(bot.cogs):
                await bot.remove_cog(cog_name)
            await bot.close()


if __name__ == "__main__":
    unittest.main()
