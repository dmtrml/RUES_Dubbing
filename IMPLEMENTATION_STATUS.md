# Статус реализации

## Текущая фаза

Phase 5: Provider-neutral voices and TTS

Статус: Phase 5A завершена; Phase 5B не начата

Технический план: `docs/PHASE_5_PLAN.md`.

## Последнее обновление

2026-06-23

## Decision summary

Проект использует macro language blocks:

- русские монологи остаются оригинальными;
- испанские диалоги дублируются на русский по спикерам в будущих фазах;
- неоднозначные блоки получают `REVIEW` и остаются видимыми для ручной проверки.

Функциональность считается implemented только после кода и проверок. Planned-функциональность не считается реализованной.

## Implemented

### Phase 0 — completed

- Монорепозиторий `apps/web` и `apps/api`.
- Next.js App Router frontend shell.
- FastAPI backend.
- SQLAlchemy/Alembic/SQLite foundation.
- Health/preflight endpoints.
- Worker skeleton.
- Provider contracts и mock-реализации.
- Русскоязычная UI оболочка, светлая/тёмная тема.
- Базовые frontend/backend тесты.
- Пользовательский запуск одной командой: `scripts/start-dev.ps1`.

### Phase 1 — completed

- Project CRUD endpoints.
- Upload видео в `data/projects/{project_id}/source/original.*`.
- Файловая структура проекта: `source`, `working`, `tts`, `output`, `logs`.
- SQLite jobs для `PROBE`.
- Worker loop для queued `PROBE` jobs через `ffprobe`.
- Jobs endpoints: список, чтение, cancel, retry.
- Frontend подключен к API: создание/удаление проекта, upload, polling jobs.
- Backend-тесты Phase 1.

### Phase 2 — completed

- FFmpeg audio extraction:
  - `working/asr.wav`: PCM 16-bit, mono, 16 kHz;
  - `working/original_audio.wav`: PCM 16-bit, stereo, 48 kHz.
- `TRANSCRIBE` job в worker.
- `POST /projects/{project_id}/analyze` создаёт `TRANSCRIBE`.
- Provider-neutral `TranscriptionProvider` contract с raw words и raw segments.
- `MockTranscriptionProvider`.
- Optional `FasterWhisperTranscriptionProvider` с ленивым импортом.
- ASR provider factory.
- Сохранение:
  - `working/words.json`;
  - `working/raw_segments.json`;
  - `working/transcript.json`.
- Preflight-диагностика `asr_provider` и `gpu`.
- Frontend кнопка `Расшифровать`.
- Backend-тесты Phase 2.

### Phase 2.5 — completed

- Добавлена таблица `media_blocks`.
- Добавлены model/enums: `MediaBlock`, `MediaBlockMode`, `DetectedLanguage`.
- Добавлена Alembic migration `0003_phase25`.
- Добавлены API endpoints:
  - `GET /projects/{project_id}/blocks`;
  - `POST /projects/{project_id}/blocks/suggest`;
  - `PUT /projects/{project_id}/blocks`;
  - `POST /projects/{project_id}/blocks/validate`.
- Добавлен heuristic block suggestion из `working/raw_segments.json`.
- Добавлена block validation:
  - invalid interval;
  - invalid mode/language;
  - out of project duration;
  - overlaps;
  - gap warnings.
- Повторный suggest сохраняет `manually_locked=true` blocks.
- API не принимает произвольные filesystem paths в block payload.
- Frontend получил минимальный block editor:
  - список блоков;
  - редактирование start/end/mode;
  - review flag;
  - lock/unlock;
  - suggest/validate/save.
- Добавлены backend и frontend tests Phase 2.5.

### Phase 3 — completed

- Добавлены таблицы `speakers` и `segments`.
- Реализованы модели/миграции SQLAlchemy/Alembic.
- Добавлен `DiarizationProvider` контракт, обновлён `MockDiarizationProvider` с имитацией сегментов.
- Добавлен `PyannoteDiarizationProvider` с ленивым импортом, поддержкой CUDA и проверкой HF_TOKEN.
- Реализована служба `diarize_project`, которая запускает diarization только для `ES_DUB` блоков, выполняет пословное сопоставление спикеров, вычисляет коллизии и классифицирует их как `SHORT_BACKCHANNEL` или `CONTENT_OVERLAP` с флагами `review_required`.
- Для `RU_ORIGINAL` блоков генерируются сегменты без спикеров и с `audio_action="KEEP_ORIGINAL"`, `skip_tts=true`.
- Добавлены endpoints `POST /projects/{project_id}/diarize`, `GET/PUT /projects/{project_id}/speakers`, `GET/PUT /projects/{project_id}/segments`.
- Написаны тесты `test_phase3_diarization.py`.
- Добавлена кнопка "Разделить по спикерам" в блоки панели.
- Реализована панель "Спикеры и реплики" для bulk-редактирования имен спикеров, спикеров реплик, текста, skip_tts и одобрения.

### Phase 4 — completed

- Добавлена таблица `glossary_terms` с project-level уникальностью исходного термина.
- Расширена модель `Segment`: language confidence, compact translation, estimated fit ratio, review flags и metadata translation provider/model.
- Реализован `TRANSLATE` job в SQLite worker.
- Переводятся только сегменты внутри `ES_DUB`; `RU_ORIGINAL` и `REVIEW` не изменяются.
- Повторный translation job не перезаписывает `approved=true` сегменты.
- Добавлены эвристика языка `ru/es/mixed/unknown`, review flags и грубый text-only `estimated_fit_ratio`.
- Добавлены `MockTranslationProvider` как default и optional `OpenAICompatibleTranslationProvider` через backend `.env`.
- Добавлены strict JSON validation и один bounded retry только для исправления формата ответа.
- Реализованы glossary API и UI редактор.
- Реализованы перевод, compact candidate, fit badge, flags, ручное редактирование и approval в UI.
- После перевода проект остаётся `READY_FOR_REVIEW`.
- SQLite является источником истины; `segments.json` и `translations.json` используются только как secondary snapshots.
- Добавлены backend Phase 4 tests и frontend translation helper tests.

### Phase 5A — completed

- Добавлены модели `VoiceProfile` и `TTSAsset` с generation history и статусами READY/FAILED/STALE.
- Добавлена Alembic migration `0005_phase5` с voice mapping для speakers и FK для segment voice/active asset.
- Расширен provider-neutral `TTSRequest`/`TTSResult` contract.
- `MockTTSProvider` создаёт настоящий deterministic PCM WAV без сети и ML-зависимостей.
- Добавлены voice resolution, provider-specific voice validation и строгий TTS eligibility gate.
- Добавлены стабильные text hash/cache key helpers, WAV duration measurement и raw fit ratio.
- Добавлены backend tests Phase 5A.
- API, worker generation, CRUD голосов и frontend Phase 5 ещё не реализованы.

## Documented target

Целевая продуктовая модель v2 описана в `Bilingual_Dubbing_MVP_TZ.md`:

- `MediaBlock` как основная единица маршрутизации;
- `RU_ORIGINAL` защищён от TTS, ducking и замены голоса;
- `ES_DUB` обрабатывается speaker-aware в будущих фазах;
- overlap metadata implemented, strict review gate enforcement planned;
- local-first VoxCPM2 через provider-neutral TTS planned;
- ElevenLabs как optional fallback planned;
- selective audio routing без обязательного Demucs/source separation planned.

## Planned

### Phase 5 — Provider-neutral voices and TTS

Phase 5A завершена; Phase 5B–5D planned. Подробный порядок работ и acceptance criteria зафиксированы в `docs/PHASE_5_PLAN.md`.

- VoiceProfile foundation implemented;
- VoxCPM2Provider;
- ElevenLabsProvider as optional fallback;
- mocks;
- reference candidate selection;
- per-segment generation;
- cache/history.

### Phase 6 — Timing fit

- duration measurement;
- atempo;
- compact retry;
- stale generations;
- overlap-aware tracks.

### Phase 6A — Selective audio routing

- protect RU audio;
- ES-only ducking;
- TTS overlay;
- fades;
- multi-track overlap mix;
- dub-only and mixed WAV.

### Phase 7 — Outputs

- SRT;
- JSON/CSV;
- preview MP4;
- reports;
- results screen.

### Phase 8 — Reliability and packaging

- recovery;
- diagnostics;
- model lifecycle/VRAM cleanup;
- Windows setup;
- regression fixture;
- smoke tests.

## Not started

- Voice CRUD, generation worker/API, history UI and real provider adapters (Phase 5B–5D).
- Timing fit (Phase 6).
- Selective audio routing (Phase 6A).
- Final outputs (Phase 7).

## Deferred

- Auth/multi-user mode.
- SaaS/cloud deployment.
- Redis/Celery/n8n.
- Google Drive/Telegram/YouTube publishing.
- Lip-sync.
- Demucs/source separation as baseline requirement.
- Universal multilingual dubbing beyond ru/es.

## Следующий шаг

1. Начать Phase 5B из `docs/PHASE_5_PLAN.md`: voice CRUD/mapping, preview, batch/single generation, history/activation/audio endpoint и stale marking.
2. Не начинать frontend Phase 5C и optional providers Phase 5D до прохождения acceptance Phase 5B.

Пользователь запускает frontend/backend/worker вручную; агенты не должны автоматически запускать серверы или долгоживущие процессы.

## Блокеры

Нет.

## Верификация

Проверка после Phase 5A:

- `.\.venv\Scripts\python.exe -m ruff check app tests` пройден.
- `.\.venv\Scripts\python.exe -m mypy app tests` пройден: 74 source files.
- `.\.venv\Scripts\python.exe -m pytest --basetemp=.pytest_temp_phase5a` пройден: 41 passed, 1 warning.
- `.\.venv\Scripts\python.exe -m alembic heads` пройден: `0005_phase5 (head)`.
- Новая SQLite БД успешно прошла полный `alembic upgrade head`.
- Migration `0005_phase5` успешно прошла downgrade до `0004_phase4` и повторный upgrade.
- Frontend checks на неизменённом коде пройдены: lint, typecheck, 6 tests и production build.
- Worker и серверы не запускались.

Проверка после Phase 4:

Бэкенд:

- `.\.venv\Scripts\python.exe -m ruff check app tests` пройден.
- `.\.venv\Scripts\python.exe -m mypy app tests` пройден: 68 source files.
- `.\.venv\Scripts\python.exe -m pytest --basetemp=.pytest_temp_phase4_review_2` пройден: 35 passed, 1 warning.
- `.\.venv\Scripts\python.exe -m alembic heads` пройден: `0004_phase4 (head)`.
- `.\.venv\Scripts\python.exe -m alembic upgrade head` пройден, миграция Phase 4 применена к локальной SQLite БД.
- `python -m app.worker.main` не запускался: worker является долгоживущим процессом.

Фронтенд:

- `npm run lint` пройден.
- `npm run typecheck` пройден.
- `npm run test` пройден: 3 test files, 6 passed.
- `npm run build` пройден.
- `npm run test:e2e` не запускался, потому что Playwright автоматически стартует dev-server.

## Known limitations

- Block suggestion heuristic минимальный: он группирует raw segments по языку, сглаживает короткие выбросы и покрывает timeline `REVIEW` gap-ами. LLM/classifier provider не добавлялся.
- Нет waveform/video timeline; frontend editor пока табличный и требует горизонтального скролла для translation review.
- `MockTranslationProvider` проверяет workflow, но не является семантическим переводчиком.
- `estimated_fit_ratio` основан только на длине текста и временном окне; измерение аудио и реальный timing fit остаются в Phase 6.
- `OpenAICompatibleTranslationProvider` добавлен как optional adapter, но живой внешний API-вызов не выполнялся в локальной верификации.
- `faster-whisper` adapter добавлен как optional provider, но зависимость не добавлена в `requirements.txt`; mock остаётся дефолтом.
- Multipart upload сейчас реализован локальным parser-ом для одного поля `file`. Перед реальными файлами до 2 ГБ нужно заменить parser на потоковый вариант или подключить `python-multipart`.
- `npm audit --omit=dev` ранее сообщал о 2 moderate vulnerabilities через встроенный в Next.js PostCSS в `next@16.2.9`; npm предлагал ломающий downgrade path, поэтому автоматическое исправление не применялось.

## Базовые зависимости

Фронтенд:

- Node 22.22.0
- npm 10.9.4
- Next.js 16.2.9
- React 19.2.7
- TypeScript 6.0.3
- Tailwind CSS 4.3.1

Бэкенд:

- Python 3.13.7
- FastAPI 0.137.2
- SQLAlchemy 2.0.51
- Alembic 1.18.4
- Pydantic Settings 2.14.2
