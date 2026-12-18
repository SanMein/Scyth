from __future__ import annotations

from openai import AsyncOpenAI

from bot import logger
from config import (
    AI_MAX_TOKENS,
    AI_SYSTEM_PROMPT,
    AITUNNEL_API_KEY,
    AITUNNEL_BASE_URL,
    AITUNNEL_MODEL,
    AITUNNEL_TIMEOUT_SECONDS,
)

_client: AsyncOpenAI | None = None


def get_client() -> AsyncOpenAI | None:
    global _client
    if _client is not None:
        return _client
    if not AITUNNEL_API_KEY:
        logger.error("Переменная AITUNNEL_API_KEY не задана в .env")
        return None
    _client = AsyncOpenAI(
        api_key=AITUNNEL_API_KEY,
        base_url=AITUNNEL_BASE_URL,
        timeout=AITUNNEL_TIMEOUT_SECONDS,
        max_retries=2,
    )
    return _client


async def ask(
    question: str,
    history: list[dict] | None = None,
    system_prompt: str | None = None,
) -> str:
    client = get_client()
    if client is None:
        return "⚠️ AI-сервис недоступен: не настроен API-ключ."

    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt or AI_SYSTEM_PROMPT},
    ]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": question})

    try:
        response = await client.chat.completions.create(
            model=AITUNNEL_MODEL,
            messages=messages,
            max_tokens=AI_MAX_TOKENS,
        )
    except Exception:
        logger.exception("Ошибка запроса к AI-сервису")
        return "⚠️ Не удалось получить ответ от AI. Попробуйте позже."

    if not response.choices:
        logger.warning("AI-сервис вернул пустой список choices")
        return "⚠️ AI не вернул ответа."

    choice = response.choices[0]
    message = choice.message
    content = getattr(message, "content", None)
    if content:
        return content.strip()

    reasoning = getattr(message, "reasoning_content", None)
    if reasoning:
        logger.info("AI-сервис вернул reasoning_content вместо content; используется доступный текст.")
        return reasoning.strip()

    finish_reason = getattr(choice, "finish_reason", None)
    logger.warning("AI-сервис вернул пустой content. finish_reason=%s", finish_reason)
    if finish_reason == "length":
        return "⚠️ Ответ оказался слишком длинным и был обрезан. Попробуйте переформулировать вопрос короче."
    return "⚠️ AI не смог дать ответ. Попробуйте ещё раз или переформулируйте вопрос."


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
