from __future__ import annotations

import re
from dataclasses import dataclass

CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
LATIN_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")
WORD_RE = re.compile(r"\b[\wÁÉÍÓÚÜÑáéíóúüñА-Яа-яЁё'-]+\b", re.UNICODE)


@dataclass(frozen=True)
class LanguageDetection:
    language: str
    confidence: float
    flags: list[str]


def detect_language(text: str) -> LanguageDetection:
    normalized = " ".join(text.split())
    cyrillic_count = len(CYRILLIC_RE.findall(normalized))
    latin_count = len(LATIN_RE.findall(normalized))
    letter_count = cyrillic_count + latin_count
    words = WORD_RE.findall(normalized)
    flags: list[str] = []

    if len(words) <= 3:
        flags.append("SHORT_LANGUAGE_SAMPLE")
    if any(char.isdigit() for char in normalized):
        flags.append("CONTAINS_NUMBER")

    if letter_count == 0:
        return LanguageDetection("unknown", 0.0, _unique(flags + ["LANGUAGE_CONFLICT"]))

    cyrillic_ratio = cyrillic_count / letter_count
    latin_ratio = latin_count / letter_count

    if cyrillic_count and latin_count:
        # A small Latin brand/name inside an otherwise Russian sentence must not force mixed.
        if cyrillic_ratio >= 0.85:
            return LanguageDetection("ru", cyrillic_ratio, flags)
        if latin_ratio >= 0.85:
            return LanguageDetection("es", latin_ratio, flags)
        return LanguageDetection(
            "mixed",
            max(cyrillic_ratio, latin_ratio),
            _unique(flags + ["MIXED_LANGUAGE"]),
        )

    if cyrillic_count:
        return LanguageDetection("ru", 1.0, flags)
    if latin_count:
        return LanguageDetection("es", 1.0, flags)
    return LanguageDetection("unknown", 0.0, _unique(flags + ["LANGUAGE_CONFLICT"]))


def merge_language_decisions(
    local: LanguageDetection,
    provider_language: str,
    provider_confidence: float | None,
    provider_flags: list[str],
) -> LanguageDetection:
    normalized_provider = (
        provider_language
        if provider_language in {"ru", "es", "mixed", "unknown"}
        else "unknown"
    )
    flags = _unique(local.flags + provider_flags)

    if local.language in {"mixed", "unknown"}:
        language = local.language
    elif normalized_provider in {"mixed", "unknown"}:
        language = normalized_provider
    elif local.language != normalized_provider:
        language = "unknown"
        flags = _unique(flags + ["LANGUAGE_CONFLICT"])
    else:
        language = local.language

    if language == "mixed":
        flags = _unique(flags + ["MIXED_LANGUAGE"])
    if language == "unknown" and local.language != normalized_provider:
        flags = _unique(flags + ["LANGUAGE_CONFLICT"])

    confidence_values = [local.confidence]
    if provider_confidence is not None:
        confidence_values.append(provider_confidence)
    confidence = (
        min(confidence_values)
        if language == "unknown"
        else sum(confidence_values) / len(confidence_values)
    )
    return LanguageDetection(language, max(0.0, min(1.0, confidence)), flags)


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))
