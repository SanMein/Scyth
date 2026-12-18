from __future__ import annotations

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = PROJECT_ROOT / "docs"
SUPPORTED_EXTENSIONS = {".txt", ".md"}


def load_project_modules():
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    from utils import rag
    from utils.storage import prepare_data_directory

    return rag, prepare_data_directory


async def main() -> None:
    rag, prepare_data_directory = load_project_modules()
    prepare_data_directory()

    if not DOCS_DIR.exists():
        print(f"Папка {DOCS_DIR} не найдена.")
        return

    files = sorted(
        file
        for file in DOCS_DIR.iterdir()
        if file.is_file() and file.suffix.casefold() in SUPPORTED_EXTENSIONS
    )
    if not files:
        print(f"В {DOCS_DIR} не найдены файлы .txt или .md.")
        return

    total_chunks = 0
    imported = 0
    for file in files:
        try:
            content = file.read_text(encoding="utf-8-sig")
            chunks = await rag.add_document(
                doc_id=file.stem,
                title=file.stem,
                content=content,
                source=f"file:{file.name}",
            )
        except (OSError, UnicodeDecodeError, RuntimeError):
            print(f"Не удалось импортировать {file.name}")
            continue

        total_chunks += chunks
        imported += 1
        print(f"{file.name} → {chunks} чанков")

    print(f"\nИтог: {imported} файлов, {total_chunks} чанков.")
    print("\nДокументы в базе:")
    for doc_id, info in sorted(rag.list_documents().items()):
        print(f"  • {doc_id} — {info['title']} ({info['chunks']} чанков)")


if __name__ == "__main__":
    asyncio.run(main())
