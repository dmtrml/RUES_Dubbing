# Phase 2.5 Technical Plan: Language Blocks

Status: implemented on 2026-06-20.

## Goal

Phase 2.5 должна добавить крупные language blocks поверх готовой Phase 2 транскрипции.

Пользователь должен получить предложенные `RU_ORIGINAL`, `ES_DUB` и `REVIEW` блоки, отредактировать границы, сохранить ручные правки и передать подтверждённые блоки будущим фазам.

Phase 2.5 не должна запускать diarization, translation, TTS или audio routing.

## Inputs

Implemented Phase 2 artifacts:

- `working/transcript.json`;
- `working/raw_segments.json`;
- `working/words.json`;
- `Project.duration_ms`.

## Data Model

Add `MediaBlock` table:

```text
id
project_id
index
start_ms
end_ms
mode
detected_language
confidence
manually_locked
review_required
created_at
updated_at
```

Allowed `mode` values:

```text
RU_ORIGINAL
ES_DUB
REVIEW
```

Allowed `detected_language` values:

```text
ru
es
unknown
```

Do not add segment, speaker, TTS or overlap tables in Phase 2.5.

## Services

### Block Suggestion

Add a small heuristic `BlockSuggestionService`:

- read `raw_segments.json`;
- group adjacent segments by detected language;
- smooth short language outliers;
- mark uncertain or missing language as `REVIEW`;
- produce non-overlapping candidate blocks;
- cover the whole project duration when duration is known.

The heuristic must be replaceable later by `BlockSuggestionProvider`, but Phase 2.5 should not add an LLM dependency.

### Block Validation

Validate:

- `start_ms < end_ms`;
- no overlaps;
- no invalid mode;
- blocks stay within project duration when duration exists;
- optional gaps become validation warnings unless product decides continuous coverage is mandatory.

Critical validation errors block confirmation.

### Manual Lock Preservation

Rerun suggestion must not overwrite `manually_locked=true` blocks.

If suggested blocks conflict with locked blocks, keep locked blocks and put conflicting generated intervals into `REVIEW` or return validation warnings.

## API

Add minimal endpoints:

```text
GET  /projects/{project_id}/blocks
POST /projects/{project_id}/blocks/suggest
PUT  /projects/{project_id}/blocks
POST /projects/{project_id}/blocks/validate
```

Behavior:

- `GET` returns saved blocks ordered by `index`.
- `suggest` creates or refreshes non-locked suggestions from Phase 2 raw segments.
- `PUT` replaces user-editable block list after validation.
- `validate` returns errors/warnings without saving.

Do not accept frontend filesystem paths.

## Frontend

Add a minimal block editor to the existing dashboard:

- list blocks in timeline order;
- edit `start_ms`, `end_ms`, `mode`;
- show `confidence`, `review_required`, `manually_locked`;
- actions: suggest, validate, save, lock/unlock.

Keep UI Russian. Do not build waveform/video editor in Phase 2.5 unless explicitly requested.

## Tests

Backend:

- migration creates `media_blocks`;
- suggestion creates non-overlapping blocks from raw segments;
- validation rejects overlaps and invalid intervals;
- locked blocks survive rerun suggestion;
- API rejects project without Phase 2 transcript;
- API never accepts raw paths.

Frontend:

- block editor renders saved blocks;
- suggest/validate/save actions call expected API;
- Russian labels fit current layout.

## Done Means

- `MediaBlock` model and migration added.
- API and service implemented.
- Minimal frontend block editor works.
- `IMPLEMENTATION_STATUS.md`, `README.md`, `docs/ARCHITECTURE.md` updated.
- `ruff`, `mypy`, `pytest`, `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build` pass.
- No diarization, translation, TTS, timing fit, selective routing or Phase 3 work started.
