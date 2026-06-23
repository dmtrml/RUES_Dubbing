from __future__ import annotations

import enum
from dataclasses import dataclass

from app.models.media_block import MediaBlockMode
from app.models.segment import Segment
from app.models.speaker import Speaker
from app.models.voice_profile import VoiceProfile, VoiceProvider


class TTSBlocker(enum.StrEnum):
    NOT_ES_DUB = "NOT_ES_DUB"
    LANGUAGE_NOT_ES = "LANGUAGE_NOT_ES"
    TRANSLATION_NOT_APPROVED = "TRANSLATION_NOT_APPROVED"
    TRANSLATION_MISSING = "TRANSLATION_MISSING"
    SKIP_TTS = "SKIP_TTS"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    VOICE_MISSING = "VOICE_MISSING"
    VOICE_INVALID = "VOICE_INVALID"


@dataclass(frozen=True)
class TTSEligibility:
    eligible: bool
    blockers: tuple[str, ...]
    voice_profile_id: str | None


def resolve_voice_profile_id(segment: Segment, speaker: Speaker | None) -> str | None:
    if segment.voice_profile_id:
        return segment.voice_profile_id
    if speaker is not None:
        return speaker.voice_profile_id
    return None


def voice_profile_is_valid(profile: VoiceProfile) -> bool:
    if profile.provider == VoiceProvider.MOCK.value:
        return True
    if profile.provider == VoiceProvider.ELEVENLABS.value:
        return bool(profile.external_voice_id and profile.external_voice_id.strip())
    if profile.provider == VoiceProvider.VOXCPM2.value:
        return bool(profile.reference_audio_path and profile.reference_audio_path.strip())
    return False


def evaluate_tts_eligibility(
    *,
    segment: Segment,
    block_mode: str | None,
    speaker: Speaker | None,
    voice_profile: VoiceProfile | None,
) -> TTSEligibility:
    blockers: list[str] = []
    if block_mode != MediaBlockMode.ES_DUB.value:
        blockers.append(TTSBlocker.NOT_ES_DUB.value)
    if segment.detected_language != "es":
        blockers.append(TTSBlocker.LANGUAGE_NOT_ES.value)
    if not segment.approved:
        blockers.append(TTSBlocker.TRANSLATION_NOT_APPROVED.value)
    if not segment.translated_text or not segment.translated_text.strip():
        blockers.append(TTSBlocker.TRANSLATION_MISSING.value)
    if segment.skip_tts:
        blockers.append(TTSBlocker.SKIP_TTS.value)
    if segment.review_required:
        blockers.append(TTSBlocker.REVIEW_REQUIRED.value)

    resolved_voice_id = resolve_voice_profile_id(segment, speaker)
    if resolved_voice_id is None or voice_profile is None:
        blockers.append(TTSBlocker.VOICE_MISSING.value)
    elif voice_profile.id != resolved_voice_id or not voice_profile_is_valid(voice_profile):
        blockers.append(TTSBlocker.VOICE_INVALID.value)

    unique_blockers = tuple(dict.fromkeys(blockers))
    return TTSEligibility(
        eligible=not unique_blockers,
        blockers=unique_blockers,
        voice_profile_id=resolved_voice_id,
    )
