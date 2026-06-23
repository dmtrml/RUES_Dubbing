from __future__ import annotations

import json
from dataclasses import asdict

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.providers.contracts import TranslationInput, TranslationOutput
from app.schemas.translation import TranslationProviderResponse
from app.services.errors import AppError


class OpenAICompatibleTranslationProvider:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def classify_and_translate(
        self,
        segments: list[TranslationInput],
        glossary: dict[str, str],
    ) -> list[TranslationOutput]:
        self._validate_settings()
        expected_ids = [segment.segment_id for segment in segments]
        messages = self._build_messages(segments, glossary)
        last_error: Exception | None = None

        for attempt in range(2):
            if attempt:
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Предыдущий ответ не прошёл проверку JSON. Верни только объект "
                            '{"items": [...]} по указанной схеме, без Markdown и пояснений.'
                        ),
                    }
                )
            try:
                response = await self._request(messages)
                parsed = TranslationProviderResponse.model_validate_json(response)
                self._validate_item_ids(parsed, expected_ids)
                return [
                    TranslationOutput(
                        segment_id=item.segment_id,
                        language=item.language,
                        language_confidence=item.language_confidence,
                        translation=item.translation,
                        compact_translation=item.compact_translation,
                        needs_review=item.needs_review,
                        flags=item.flags,
                    )
                    for item in parsed.items
                ]
            except (ValidationError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                last_error = exc

        raise AppError(
            "TRANSLATION_RESPONSE_INVALID",
            f"Провайдер перевода вернул неверный JSON: {last_error}",
        )

    async def shorten(self, text: str, target_duration_ms: int) -> str:
        # Phase 4 does not run an automatic shortening pipeline.
        return text

    def _validate_settings(self) -> None:
        missing: list[str] = []
        if not self._settings.llm_base_url:
            missing.append("LLM_BASE_URL")
        if not self._settings.llm_model:
            missing.append("LLM_MODEL")
        if not self._settings.llm_api_key:
            missing.append("LLM_API_KEY")
        if missing:
            raise AppError(
                "TRANSLATION_PROVIDER_NOT_CONFIGURED",
                f"Не настроены параметры: {', '.join(missing)}.",
            )

    async def _request(self, messages: list[dict[str, str]]) -> str:
        url = f"{self._settings.llm_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._settings.llm_model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": messages,
        }
        try:
            async with httpx.AsyncClient(timeout=self._settings.llm_timeout_seconds) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise AppError(
                "TRANSLATION_PROVIDER_ERROR",
                f"Ошибка запроса к провайдеру перевода: {exc}",
            ) from exc

        body = response.json()
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("В ответе отсутствует choices[0].message.content") from exc
        if not isinstance(content, str):
            raise TypeError("Содержимое ответа должно быть строкой JSON")
        return content

    def _build_messages(
        self,
        segments: list[TranslationInput],
        glossary: dict[str, str],
    ) -> list[dict[str, str]]:
        system = (
            "Ты переводчик испанских интервью на естественный разговорный русский. "
            "Для каждого сегмента определи язык: ru, es, mixed или unknown. Переводи только es. "
            "Не добавляй факты, сохраняй имена, числа и единицы измерения, соблюдай glossary. "
            "Дай обычный перевод и более короткий compact_translation как кандидат. "
            "Верни строго JSON-объект с ключом items. Каждый item содержит segment_id, language, "
            "language_confidence, translation, compact_translation, needs_review и flags. "
            "Для ru, mixed и unknown translation и compact_translation должны быть null."
        )
        user_payload = {
            "glossary": glossary,
            "segments": [asdict(segment) for segment in segments],
        }
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
        ]

    @staticmethod
    def _validate_item_ids(
        response: TranslationProviderResponse,
        expected_ids: list[str],
    ) -> None:
        result_ids = [item.segment_id for item in response.items]
        if len(result_ids) != len(set(result_ids)):
            raise ValueError("Провайдер вернул дублирующиеся segment_id")
        if set(result_ids) != set(expected_ids):
            raise ValueError("Набор segment_id в ответе не совпадает с запросом")
