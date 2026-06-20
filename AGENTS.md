# AGENTS.md

## Mission

Build a local single-user MVP for Russian-Spanish interview dubbing.
Follow `Bilingual_Dubbing_MVP_TZ.md`. Do not expand scope independently.

## Read Before Work

1. `AGENTS.md`
2. `IMPLEMENTATION_STATUS.md`
3. `Bilingual_Dubbing_MVP_TZ.md`
4. Relevant code and docs for the current phase

## Work Rule

Implement only the current phase from `IMPLEMENTATION_STATUS.md`.
Do not start the next phase without explicit user instruction.
Do not start frontend, backend, worker, or other long-running servers unless the user explicitly asks for it.
Documentation and code must clearly distinguish implemented behavior from planned target behavior.

## Forbidden Scope

Do not add auth, multi-user mode, Redis, Celery, n8n, cloud/SaaS infrastructure, payments, YouTube publishing, Google Drive/Telegram integration, or automatic voice cloning.

## Architecture Rules

- Frontend: Next.js App Router, TypeScript strict, Tailwind CSS, shadcn/ui-style local components.
- Backend: FastAPI, Pydantic Settings, SQLAlchemy 2, Alembic, SQLite.
- Heavy work must run through jobs and a worker, not inside HTTP requests.
- External integrations must use provider interfaces.
- Every provider must have a mock implementation.
- TTS must remain provider-neutral. Do not hard-code ElevenLabs into the pipeline; choose concrete TTS backends through adapter implementations and settings.
- Do not replace faster-whisper with WhisperX without a separate explicit decision. WhisperX may be considered later as an AlignmentProvider, not as an automatic rewrite.
- Do not add Demucs/source separation to the main pipeline before Phase 6A experiments.
- Do not make ElevenLabs mandatory. VoxCPM2 is the planned local-first TTS provider; ElevenLabs is optional fallback.
- Do not overwrite manually locked language blocks without explicit user confirmation.
- Do not hide overlap uncertainty; content overlap must remain visible to human review.
- UI text is Russian.
- Code, API fields, DB fields, and filenames are English.
- Secrets stay only in backend `.env`.
- Frontend must never receive secrets.
- Files are accessed by IDs, not arbitrary frontend paths.

## Before Each Phase

State:

1. phase goal;
2. files to create or modify;
3. Windows commands to run and verify.

## Done Means

- phase scope implemented;
- docs updated if setup or behavior changed;
- `IMPLEMENTATION_STATUS.md` updated;
- implemented/planned status kept accurate;
- lint, type-check, and tests run;
- results recorded;
- run commands are documented for the user instead of auto-starting servers;
- no next-phase work started.
