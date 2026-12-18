from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utils import rag


class RagTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "knowledge_base.json"
        self.path.write_text("{}", encoding="utf-8")
        self.patch = patch.object(rag, "DOCS_FILE", self.path)
        self.patch.start()

    async def asyncTearDown(self) -> None:
        self.patch.stop()
        self.temp_dir.cleanup()

    async def test_add_search_update_and_delete(self) -> None:
        chunks = await rag.add_document(
            doc_id="reglament",
            title="Регламент",
            content="Порядок регистрации участника ЧВК MSF-043 и выдачи ролей.",
            source="test",
        )
        self.assertGreaterEqual(chunks, 1)

        results = await rag.search("регистрация участника")
        self.assertTrue(results)
        self.assertEqual(results[0]["doc_id"], "reglament")

        old_count, new_count = await rag.replace_document(
            doc_id="reglament",
            title="Регламент обновлён",
            content="Порядок назначения должностных лиц и изменения структуры подразделения.",
            source="test-update",
        )
        self.assertGreaterEqual(old_count, 1)
        self.assertGreaterEqual(new_count, 1)
        self.assertEqual(rag.list_documents()["reglament"]["title"], "Регламент обновлён")

        removed = await asyncio.to_thread(rag.delete_document, "reglament")
        self.assertEqual(removed, new_count)
        self.assertEqual(rag.list_documents(), {})

    def test_chunk_overlap_validation(self) -> None:
        with self.assertRaises(ValueError):
            rag._chunk("sample text", size=10, overlap=10)

    async def test_document_file_is_valid_json_after_write(self) -> None:
        await rag.add_document(
            doc_id="example",
            title="Example",
            content="A complete document body.",
        )
        content = self.path.read_text(encoding="utf-8")
        self.assertIn('"example"', content)
        self.assertFalse(any(self.path.parent.glob("*.tmp")))


if __name__ == "__main__":
    unittest.main()
