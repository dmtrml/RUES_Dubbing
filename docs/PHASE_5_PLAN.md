# Phase 5 Technical Plan: Provider-neutral voices and TTS

Status: Phase 5A completed on 2026-06-23. Phase 5B–5D have not started.

## Goal

Добавить генерацию русской озвучки только для подтверждённых реплик `ES_DUB`, сохранив TTS provider-neutral.

Пользователь должен уметь:

- создавать голосовые профили;
- назначать голос спикеру и переопределять его для отдельного сегмента;
- видеть preview по символам, cache hits и новым запросам;
- генерировать TTS пакетно и для одной реплики;
- хранить историю генераций;
- выбирать активную версию;
- прослушивать WAV через backend по ID.

Default provider — `mock`. Целевой local-first provider — `VoxCPM2Provider`. `ElevenLabsProvider` — optional fallback.

## Gate Before Implementation

Gate выполнен:

- Phase 4 зафиксирована отдельным commit `1dff2a0`;
- Phase 4 и preparation commit Phase 5 влиты в актуальный `main`;
- реализация ведётся в отдельной ветке `feature/phase5-tts`;
- локальный `Documentation_Patch_Bilingual_Dubbing_v2.md` исключён через `.git/info/exclude` и не попадает в commits.

## Scope

В Phase 5 входят:

- `VoiceProfile`;
- speaker-level voice mapping;
- optional segment override;
- `TTSAsset` history;
- provider-neutral contract;
- полезный `MockTTSProvider`, создающий настоящий WAV;
- `GENERATE_TTS` worker flow;
- preview, cache, single-segment regeneration;
- stale assets после изменения текста или голоса;
- UI голосов, preview и истории;
- optional VoxCPM2/ElevenLabs adapters после mock acceptance.

Не входят:

- automatic shortening;
- `atempo`;
- timing fit automation;
- ducking, overlay и mixing;
- `dub_ru.wav`, preview MP4 и render.

Это Phase 6, 6A и 7.

## Existing Foundation

Уже есть, но пока является только scaffolding:

- `Segment.voice_profile_id`;
- `Segment.active_tts_asset_id`;
- `JobType.GENERATE_TTS` и `REGENERATE_SEGMENT`;
- placeholder `POST /projects/{project_id}/generate-tts`;
- placeholder `TTSProvider`, `TTSRequest`, `TTSResult`;
- placeholder `MockTTSProvider`;
- TTS settings в `Settings` и `.env.example`;
- project directory `tts/`;
- project statuses `READY_FOR_TTS` и `GENERATING_TTS`.

## Data Model

### VoiceProfile

Глобальная локальная библиотека голосов:

```text
id
provider                     mock | voxcpm2 | elevenlabs
display_name
external_voice_id            nullable
reference_audio_path         nullable, backend-owned
reference_text               nullable
notes                        nullable
settings_json
created_at
updated_at
```

Правила:

- секреты не хранятся в БД;
- frontend не передаёт filesystem path;
- reference audio копируется в `DATA_DIR/voices/{voice_profile_id}/reference.wav`;
- удаление используемого профиля отклоняется.

Добавить `Speaker.voice_profile_id` как default voice.

Порядок выбора голоса:

```text
Segment.voice_profile_id override
-> Speaker.voice_profile_id
-> VOICE_MISSING blocker
```

### TTSAsset

```text
id
segment_id
voice_profile_id
generation_number
provider
external_request_id          nullable
model_id
cache_key
text_hash
settings_json
source_path
wav_path
duration_ms
fit_ratio                    raw ratio only
status                       READY | FAILED | STALE
error_code                   nullable
error_message                nullable
cache_source_asset_id        nullable
created_at
```

Constraints:

- unique `(segment_id, generation_number)`;
- успешные файлы не перезаписываются;
- старые версии не удаляются при regeneration;
- active asset обязан принадлежать тому же сегменту;
- failed attempt сохраняется в history.

## Stale Rules

Активный asset становится `STALE`, но файл не удаляется, при изменении:

- `source_text` или `translated_text`;
- выбранного compact translation;
- языка или `skip_tts`;
- speaker assignment;
- segment voice override;
- default voice спикера.

## File Layout

```text
data/voices/{voice_profile_id}/reference.wav

data/projects/{project_id}/tts/{segment_id}/generation_0001/
  source.<provider_ext>
  audio.wav
```

Все пути создаёт backend и проверяет через `ensure_inside_data_dir`.

## Eligibility Gate

Сегмент допускается к TTS только когда:

```text
MediaBlock.mode == ES_DUB
detected_language == es
approved == true
skip_tts == false
translated_text is not empty
review_required == false
voice resolves successfully
```

`RU_ORIGINAL`, `REVIEW`, mixed/unknown и unapproved всегда исключаются.

Preview возвращает blocker codes, а не молча пропускает реплики:

```text
NOT_ES_DUB
LANGUAGE_NOT_ES
TRANSLATION_NOT_APPROVED
TRANSLATION_MISSING
SKIP_TTS
REVIEW_REQUIRED
VOICE_MISSING
VOICE_INVALID
```

## Project Status

```text
READY_FOR_REVIEW
-> READY_FOR_TTS       when the gate passes
-> GENERATING_TTS      while job runs
-> READY_FOR_TTS       after Phase 5 generation
```

Phase 5 не выставляет `READY_TO_RENDER`, потому что timing fit ещё не реализован.

Ошибка одной реплики не должна переводить весь проект в `FAILED`. Job возвращает partial result.

## Provider Contract

`TTSRequest` должен содержать:

```text
segment_id
text
language_code
previous_text / next_text
voice_profile_id
external_voice_id
reference_audio_path / reference_text
model_id
provider settings
backend-owned output_dir
```

`TTSResult` должен содержать:

```text
provider
model_id
source_path
external_request_id
```

Service layer отвечает за cache, DB, numbering, WAV normalization, duration, fit ratio, stale state и project/job status.

## Cache

```text
sha256(provider + voice fingerprint + model_id + normalized text + settings)
```

Cache lookup ограничить текущим проектом. На cache hit provider не вызывается, но создаётся новая history row и отдельный generation directory.

## Mock Provider Acceptance

`MockTTSProvider` обязан:

- создавать валидный PCM WAV стандартной библиотекой Python;
- иметь детерминированную длительность от длины текста;
- работать без сети и ML dependencies;
- поддерживать разные deterministic voice variants;
- проходить полный UI/API/worker workflow.

## API Plan

```text
GET    /voices
POST   /voices
PATCH  /voices/{voice_profile_id}
DELETE /voices/{voice_profile_id}
POST   /voices/{voice_profile_id}/reference
POST   /voices/{voice_profile_id}/test

PUT  /projects/{project_id}/speakers
GET  /projects/{project_id}/tts-preview
POST /projects/{project_id}/generate-tts

GET  /segments/{segment_id}/tts-assets
POST /segments/{segment_id}/generate
POST /segments/{segment_id}/activate-tts/{tts_asset_id}
GET  /tts-assets/{tts_asset_id}/audio
```

Speaker bulk update должен атомарно отклонять duplicate/unknown IDs, как segment bulk update Phase 4.

## Worker Flow

1. Пересчитать preview.
2. Выставить `GENERATING_TTS`.
3. Обрабатывать eligible segments по timeline.
4. Проверять cancellation между сегментами.
5. Проверить cache.
6. Создать generation directory/history row.
7. Вызвать provider только на cache miss.
8. Нормализовать output в WAV.
9. Измерить duration и raw fit ratio.
10. Активировать успешный asset.
11. Записать per-segment errors без rollback успешных.
12. Вернуть summary и восстановить `READY_FOR_TTS` либо `READY_FOR_REVIEW`.

## Implementation Order

### Phase 5A — DB, contracts, mock, tests — completed

Implemented:

- migration `0005_phase5`;
- `VoiceProfile`, `TTSAsset` and speaker/segment foreign keys;
- provider-neutral TTS request/result contract;
- voice resolution and provider-specific eligibility validation;
- stable text hash and cache key;
- real deterministic mock PCM WAV;
- WAV duration measurement and raw fit ratio;
- 6 targeted Phase 5A tests; full backend suite is 41 passed.

### Phase 5B — services, worker, API

- CRUD/mapping;
- preview;
- batch and single generation;
- history/activation/audio endpoint;
- stale marking;
- preflight and job results.

### Phase 5C — frontend

- voice library;
- speaker mapping;
- preview modal/panel;
- segment TTS status/history/play/regenerate;
- Russian labels and error states.

### Phase 5D — optional providers

- `ElevenLabsProvider` through existing `httpx`;
- `VoxCPM2Provider` with lazy dependencies;
- reference candidate selection;
- provider-specific preflight.

Mock pipeline must be accepted before 5D.

## Planned Backend Files

Create:

```text
apps/api/alembic/versions/0005_phase5_tts.py
apps/api/app/models/voice_profile.py
apps/api/app/models/tts_asset.py
apps/api/app/schemas/voices.py
apps/api/app/schemas/tts.py
apps/api/app/api/v1/routes/voices.py
apps/api/app/api/v1/routes/tts.py
apps/api/app/services/voices.py
apps/api/app/services/tts.py
apps/api/app/services/tts_cache.py
apps/api/app/services/audio_duration.py
apps/api/tests/test_phase5_tts.py
```

Modify:

```text
apps/api/alembic/env.py
apps/api/app/models/__init__.py
apps/api/app/models/speaker.py
apps/api/app/models/segment.py
apps/api/app/providers/contracts.py
apps/api/app/providers/factory.py
apps/api/app/providers/mocks.py
apps/api/app/schemas/speakers.py
apps/api/app/schemas/segments.py
apps/api/app/api/v1/router.py
apps/api/app/api/v1/routes/projects.py
apps/api/app/api/v1/routes/speakers.py
apps/api/app/api/v1/routes/segments.py
apps/api/app/services/jobs.py
apps/api/app/services/preflight.py
apps/api/app/services/segment_files.py
apps/api/tests/test_providers.py
```

## Planned Frontend Files

Create:

```text
apps/web/lib/tts.ts
apps/web/tests/tts.test.ts
```

Potential components:

```text
apps/web/components/voices-panel.tsx
apps/web/components/tts-history.tsx
```

Modify:

```text
apps/web/lib/api.ts
apps/web/components/project-dashboard.tsx
apps/web/components/pipeline-steps.tsx
```

## Critical Tests

- voice resolution override > speaker default;
- duplicate/unknown speaker IDs rejected atomically;
- preview excludes RU/REVIEW/mixed/unknown/unapproved;
- only approved `ES_DUB` generates;
- mock writes playable WAV;
- cache hit avoids provider call;
- regeneration preserves generation 1;
- manual edit marks active asset stale;
- one failure preserves other successful assets;
- activation validates ownership;
- audio endpoint uses asset ID and blocks path traversal;
- project never becomes `READY_TO_RENDER` in Phase 5.

## Acceptance Scenario

```text
approve one Spanish segment
-> create mock voice
-> assign it to speaker
-> preview shows one eligible segment
-> GENERATE_TTS creates valid WAV and TTSAsset
-> UI can play active generation
-> regenerate creates generation 2 and preserves generation 1
-> edit translation marks active asset STALE
-> RU_ORIGINAL gets no TTS asset
```

## Done Means

- Phase 4 separately committed;
- mock end-to-end works without network;
- SQLite remains source of truth;
- voice CRUD/mapping, preview, generation, history, cache and stale rules work;
- files are served only by IDs;
- no Phase 6/6A/7 behavior is added;
- docs/status are accurate;
- all checks pass.

## Windows Verification Commands

Backend:

```powershell
cd apps/api
.\.venv\Scripts\Activate.ps1
python -m ruff check app tests
python -m mypy app tests
python -m pytest --basetemp=.pytest_temp_phase5
python -m alembic heads
python -m alembic upgrade head
python -m alembic current
```

Frontend:

```powershell
cd apps/web
npm run lint
npm run typecheck
npm run test
npm run build
```

Long-running servers are not started automatically.
