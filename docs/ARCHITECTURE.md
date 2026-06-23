# Архитектура

## Цель

MVP — локальный однопользовательский инструмент для русско-испанского дубляжа интервью.

Новая v2-цель: маршрутизировать обработку через крупные языковые блоки:

- `RU_ORIGINAL` — сохранить оригинальный русский звук;
- `ES_DUB` — транскрибировать, разделить спикеров, перевести и озвучить;
- `REVIEW` — отправить человеку на решение.

## Текущая реализация

Implemented:

- Next.js frontend shell;
- FastAPI backend;
- SQLite/Alembic;
- project CRUD;
- upload;
- project filesystem;
- `PROBE` jobs;
- worker loop;
- `ffprobe` metadata;
- `TRANSCRIBE` jobs;
- FFmpeg audio extraction;
- `working/asr.wav`;
- `working/original_audio.wav`;
- provider-neutral transcription contract;
- `MockTranscriptionProvider`;
- optional `FasterWhisperTranscriptionProvider`;
- raw `words.json`, `raw_segments.json`, `transcript.json`;
- ASR/GPU preflight diagnostics;
- `MediaBlock` persistence;
- block suggestion/validation API;
- minimal block editor;
- frontend polling jobs and `Расшифровать` action;
- `DIARIZE` jobs in worker;
- provider-neutral diarization contract (`DiarizationProvider`);
- `MockDiarizationProvider` and optional `PyannoteDiarizationProvider`;
- DB models for `Speaker` and `Segment` (including migration);
- diarization API routes for speakers and segments;
- frontend panel for speakers and segments, and "Разделить по спикерам" action;
- Spanish-only `TRANSLATE` jobs;
- project glossary in SQLite;
- provider-neutral mock/openai-compatible translation;
- compact translation candidate, estimated fit ratio and manual approval flow.

Not implemented yet:

- VoxCPM2 / ElevenLabs TTS (Phase 5);
- timing fit (Phase 6);
- selective audio routing (Phase 6A);
- outputs (Phase 7).

## Целевая схема

```text
Browser
  |
Next.js
  |
FastAPI + SQLite
  |
Worker
  ├── FFmpeg
  ├── faster-whisper
  ├── Block suggestion/classification
  ├── pyannote diarization
  ├── TranslationProvider
  ├── TTSProvider
  │     ├── VoxCPM2Provider
  │     ├── ElevenLabsProvider
  │     └── MockTTSProvider
  ├── TimingFitService
  └── SelectiveAudioRouter
```

Тяжёлые задачи выполняются worker-ом через SQLite jobs. HTTP endpoints создают jobs и возвращают статус.

Пользователь сам запускает frontend, backend и worker. Агенты не должны автоматически запускать долгоживущие процессы.

## Data ownership

- SQLite хранит состояние приложения.
- `data/projects/{project_id}` хранит project files.
- Frontend никогда не отправляет произвольные filesystem paths.
- API предоставляет доступ к файлам только по ID ресурсов.

## Files

Implemented Phase 2 artifacts:

```text
data/projects/{project_id}/working/
├── asr.wav
├── original_audio.wav
├── words.json
├── raw_segments.json
└── transcript.json
```

`asr.wav` предназначен для ASR: mono, 16 kHz, PCM 16-bit.

`original_audio.wav` предназначен для будущего selective routing: stereo, 48 kHz, PCM 16-bit.

## Jobs

Implemented:

- `PROBE`
- `TRANSCRIBE`
- `DIARIZE`
- `TRANSLATE`

Present in code as placeholders / planned:

- `GENERATE_TTS`
- `REGENERATE_SEGMENT`
- `RENDER_OUTPUTS`

Planned target:

- `TRANSLATE_ES_SEGMENTS`
- `FIT_TIMING`
- `RENDER_DUB_TRACK`
- `RENDER_MIX`

## Providers

External/heavy integrations закрываются adapter-ами:

- `TranscriptionProvider`
- `AlignmentProvider`
- `BlockSuggestionProvider`
- `DiarizationProvider`
- `TranslationProvider`
- `TTSProvider`
- `AudioRouter`

Implemented transcription providers:

- `MockTranscriptionProvider`;
- `FasterWhisperTranscriptionProvider` as optional adapter.

`faster-whisper` импортируется лениво. Если зависимость не установлена, provider возвращает понятную ошибку. Mock остаётся дефолтом для локальной разработки и тестов.

WhisperX не должен автоматически заменять faster-whisper; позднее он может быть отдельным `AlignmentProvider`.

Implemented diarization providers:

- `MockDiarizationProvider`;
- `PyannoteDiarizationProvider` as optional adapter.

`pyannote.audio` импортируется лениво. Если библиотека не установлена или отсутствует `HF_TOKEN`, адаптер возвращает понятную ошибку, позволяя запускать тесты и Mock-провайдер без установки тяжелых ML зависимостей.

Implemented translation providers:

- `MockTranslationProvider` as the default end-to-end test provider;
- `OpenAICompatibleTranslationProvider` as an optional backend adapter configured through `.env`.

Translation reads and writes primary state in SQLite. `working/translations.json` and `working/segments.json` are secondary snapshots for export/debug and never replace the database as the source of truth.

## Language blocks

`MediaBlock` — implemented основная единица маршрутизации.

Implemented Phase 2.5:

- SQLAlchemy model `MediaBlock`;
- Alembic migration `0003_phase25`;
- endpoints for list/suggest/save/validate;
- heuristic suggestion from `working/raw_segments.json`;
- validation for intervals, overlaps, gaps and duration bounds;
- preservation of `manually_locked` blocks on rerun suggestion;
- minimal frontend table editor.

Инварианты:

- блоки не перекрываются;
- `RU_ORIGINAL` не получает TTS, ducking или замену голоса;
- `ES_DUB` может получать diarization, translation и TTS;
- ручной `manually_locked` блок не перезаписывается без подтверждения.

## Diarization & Overlaps (Phase 3)

Диаризация запускается только для блоков, подтвержденных как `ES_DUB`. Блоки `RU_ORIGINAL` полностью защищены от конвейера диаризации.

Основные сущности в БД:
- `Speaker` (спикеры проекта с уникальным идентификатором `speaker_id` вида `SPEAKER_01` и пользовательским именем `name`).
- `Segment` (реплики спикеров со временем начала/окончания, ссылкой на спикера, оригинальным текстом, пословным списком `words`, а также флагами `skip_tts` и `review_required`).

Классификация перекрытий (Overlap classification):
- `NONE` — нет перекрытия;
- `SHORT_BACKCHANNEL` — короткое (до 1.5 сек) перебивание/поддакивание. Не помечается флагом `review_required` по умолчанию;
- `CONTENT_OVERLAP` — длительное перекрытие речей спикеров. Требует ручного внимания, помечается флагом `review_required`.

Все сомнительные или накладывающиеся сегменты помечаются флагом `review_required` и отображаются в UI для обязательного ручного разбора, сохраняя uncertainty видимой для пользователя.

Результаты диаризации дублируются в JSON-файлы:
- `data/projects/{project_id}/working/diarization.json` (сырые данные провайдера);
- `data/projects/{project_id}/working/segments.json` (список сегментов/реплик).

## Translation (Phase 4)

Only segments whose `MediaBlock.mode` is `ES_DUB` are eligible. `RU_ORIGINAL` and `REVIEW` stay untouched. A repeated job skips every `approved=true` segment.

Stored per segment:

- `detected_language` and `language_confidence`;
- `translated_text`;
- `compact_translation` as a manual candidate;
- `estimated_fit_ratio` as a text-only approximation;
- `review_flags_json`;
- provider/model metadata and approval state.

The project remains `READY_FOR_REVIEW` after translation. Phase 4 does not measure audio duration, run `atempo`, regenerate shorter text automatically, synthesize speech or render media.

## TTS

TTS provider-neutral:

- `MockTTSProvider` — implemented deterministic PCM WAV foundation;
- `VoxCPM2Provider` — planned local-first provider;
- `ElevenLabsProvider` — optional fallback.

Phase 5A implemented:

- global `VoiceProfile` persistence;
- per-speaker default and per-segment override references;
- `TTSAsset` generation history with READY/FAILED/STALE statuses;
- deterministic cache/text hashing;
- provider-specific eligibility validation;
- WAV duration measurement and raw fit ratio.

Pipeline не должен быть привязан к ElevenLabs. Полный план API, worker, cache/history и UI описан в `docs/PHASE_5_PLAN.md`.

Phase 5A не выполняет generation jobs, shortening, timing fit, routing или rendering. Эти runtime flows начинаются с Phase 5B и далее.

## Selective audio routing

Planned Phase 6A.

Базовое правило:

```text
RU_ORIGINAL:
    original gain = 1.0
    TTS gain = 0

ES_DUB silence/non-speech:
    original gain = 1.0

ES_DUB speech with DUCK_AND_DUB:
    duck original with fades
    overlay active TTS clip
```

Demucs/source separation не является baseline acceptance criterion.

## Security

- Bind по умолчанию `127.0.0.1`.
- Secrets только в backend `.env`.
- Secrets не возвращаются frontend и не пишутся в logs.
- `data/` и `.env` не коммитятся.
