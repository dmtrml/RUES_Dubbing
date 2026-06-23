from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping


def normalize_tts_text(text: str) -> str:
    return " ".join(text.split()).strip()


def tts_text_hash(text: str) -> str:
    return hashlib.sha256(normalize_tts_text(text).encode("utf-8")).hexdigest()


def canonical_tts_settings(settings: Mapping[str, object]) -> str:
    return json.dumps(settings, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def build_tts_cache_key(
    *,
    provider: str,
    voice_fingerprint: str,
    model_id: str,
    text: str,
    settings: Mapping[str, object],
) -> str:
    payload = "\n".join(
        [
            provider.strip().lower(),
            voice_fingerprint.strip(),
            model_id.strip(),
            normalize_tts_text(text),
            canonical_tts_settings(settings),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
