from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import tempfile
import threading
from collections import Counter
from typing import Any

from config import KNOWLEDGE_BASE_FILE

logger = logging.getLogger("scyth.rag")
DOCS_FILE = KNOWLEDGE_BASE_FILE
_storage_lock = threading.RLock()


def _load() -> dict[str, dict[str, Any]]:
    with _storage_lock:
        if not DOCS_FILE.exists():
            return {}
        try:
            with DOCS_FILE.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except json.JSONDecodeError as exc:
            logger.exception("Файл базы знаний содержит некорректный JSON: %s", DOCS_FILE)
            raise RuntimeError(f"Файл базы знаний повреждён: {DOCS_FILE}") from exc
        if not isinstance(data, dict):
            raise RuntimeError(f"Некорректная структура базы знаний: {DOCS_FILE}")
        return data


def _save(data: dict[str, dict[str, Any]]) -> None:
    DOCS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with _storage_lock:
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{DOCS_FILE.name}.",
            suffix=".tmp",
            dir=DOCS_FILE.parent,
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                json.dump(data, file, ensure_ascii=False, indent=2)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary_name, DOCS_FILE)
        except Exception:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
            raise


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[а-яёa-z0-9]{2,}", text.casefold())


def _chunk(text: str, size: int = 800, overlap: int = 100) -> list[str]:
    if size < 1 or overlap < 0 or overlap >= size:
        raise ValueError("Размер чанка должен быть положительным, а overlap — меньше размера чанка.")

    chunks: list[str] = []
    lines = text.split("\n")
    current: list[str] = []
    current_len = 0

    for line in lines:
        is_new_section = bool(re.match(r"^\s*\d+[\.\)]\s+", line)) or bool(
            re.match(r"^\s*\*\*\d+", line)
        )
        if is_new_section and current_len >= size:
            chunks.append("\n".join(current).strip())
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += len(line) + 1
            if current_len >= size * 2:
                chunks.append("\n".join(current).strip())
                current = []
                current_len = 0

    if current:
        chunks.append("\n".join(current).strip())

    final: list[str] = []
    for chunk in chunks:
        if len(chunk) <= size * 2:
            final.append(chunk)
            continue
        start = 0
        while start < len(chunk):
            end = start + size
            final.append(chunk[start:end].strip())
            start = end - overlap

    return [chunk for chunk in final if chunk]


def _add_document_sync(
    doc_id: str,
    title: str,
    content: str,
    source: str,
    tags: list[str] | None,
) -> int:
    data = _load()
    chunks = _chunk(content)
    data[doc_id] = {
        "title": title,
        "source": source,
        "tags": tags or [],
        "chunks": chunks,
    }
    _save(data)
    logger.info("Добавлен документ %s (%s чанков)", title, len(chunks))
    return len(chunks)


async def add_document(
    *,
    doc_id: str,
    title: str,
    content: str,
    source: str = "",
    tags: list[str] | None = None,
) -> int:
    return await asyncio.to_thread(_add_document_sync, doc_id, title, content, source, tags)


async def replace_document(
    *,
    doc_id: str,
    title: str,
    content: str,
    source: str = "",
) -> tuple[int, int]:
    def operation() -> tuple[int, int]:
        data = _load()
        previous = data.get(doc_id, {})
        old_count = len(previous.get("chunks", []))
        chunks = _chunk(content)
        data[doc_id] = {
            "title": title,
            "source": source,
            "tags": previous.get("tags", []),
            "chunks": chunks,
        }
        _save(data)
        logger.info("Обновлён документ %s (%s чанков)", title, len(chunks))
        return old_count, len(chunks)

    return await asyncio.to_thread(operation)


def _search_sync(query: str, top_k: int) -> list[dict[str, Any]]:
    data = _load()
    if not data:
        return []

    query_tokens = set(_tokenize(query))
    if not query_tokens:
        return []

    scored: list[dict[str, Any]] = []
    query_lower = query.casefold()

    for doc_id, document in data.items():
        for index, chunk in enumerate(document.get("chunks", [])):
            chunk_tokens = _tokenize(chunk)
            if not chunk_tokens:
                continue

            counter = Counter(chunk_tokens)
            hits = sum(1 for token in query_tokens if token in counter)
            weight = sum(min(counter[token], 3) for token in query_tokens if token in counter)
            score = hits * 2 + weight

            if len(query_lower) > 8 and query_lower in chunk.casefold():
                score += 10

            if score > 0:
                scored.append(
                    {
                        "text": chunk,
                        "title": document.get("title", doc_id),
                        "source": document.get("source", ""),
                        "doc_id": doc_id,
                        "chunk_index": index,
                        "score": score,
                    }
                )

    scored.sort(key=lambda result: result["score"], reverse=True)
    return scored[:max(1, top_k)]


async def search(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    if top_k < 1:
        return []
    return await asyncio.to_thread(_search_sync, query, top_k)


def delete_document(doc_id: str) -> int:
    with _storage_lock:
        data = _load()
        document = data.get(doc_id)
        if document is None:
            return 0
        amount = len(document.get("chunks", []))
        del data[doc_id]
        _save(data)
    logger.info("Удалён документ %s (%s чанков)", doc_id, amount)
    return amount


def get_document(doc_id: str) -> dict[str, Any] | None:
    data = _load()
    return data.get(doc_id)


def list_documents() -> dict[str, dict[str, Any]]:
    data = _load()
    return {
        doc_id: {
            "title": document.get("title", doc_id),
            "source": document.get("source", ""),
            "chunks": len(document.get("chunks", [])),
        }
        for doc_id, document in data.items()
    }
