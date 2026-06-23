from __future__ import annotations

import re

WORD_RE = re.compile(r"\b[\wА-Яа-яЁё'-]+\b", re.UNICODE)


def estimate_speech_duration_ms(text: str) -> int:
    normalized = " ".join(text.split())
    if not normalized:
        return 0

    words = WORD_RE.findall(normalized)
    word_based_ms = int(len(words) / 2.6 * 1000)
    char_based_ms = int(len(normalized) / 14.0 * 1000)
    punctuation_pause_ms = sum(normalized.count(mark) for mark in ",;:—-") * 120
    sentence_pause_ms = sum(normalized.count(mark) for mark in ".?!") * 220
    return max(450, max(word_based_ms, char_based_ms) + punctuation_pause_ms + sentence_pause_ms)


def estimated_fit_ratio(text: str | None, target_duration_ms: int) -> float | None:
    if not text or target_duration_ms <= 0:
        return None
    return round(estimate_speech_duration_ms(text) / target_duration_ms, 3)


def fit_review_flags(ratio: float | None) -> list[str]:
    if ratio is not None and ratio > 1.35:
        return ["TRANSLATION_TOO_LONG"]
    return []
