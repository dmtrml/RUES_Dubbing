# Bilingual Dubbing MVP

Локальное веб-приложение MVP для русско-испанского дубляжа интервью. Оно разработано для автоматизации рутинной обработки, сохраняя сомнительные сегменты видимыми для проверки человеком.

## Текущее состояние

Implemented:
- **Phase 0** — скелет приложения (Next.js frontend, FastAPI backend, SQLite/Alembic, worker skeleton, mock providers).
- **Phase 1** — проекты, upload, ffprobe metadata, SQLite jobs, worker loop для `PROBE`, polling UI.
- **Phase 2** — FFmpeg audio extraction, `TRANSCRIBE` job, mock/faster-whisper ASR providers, raw words/segments, ASR/GPU preflight diagnostics.
- **Phase 2.5** — MediaBlock persistence, block suggestion/validation API, minimal block editor.
- **Phase 3** — Spanish diarization, speaker assignment, overlap metadata and classification, review flags, and speakers/segments panel in UI.
- **Phase 4** — Spanish-only translation, project glossary, compact translation candidate, estimated fit ratio and manual approval flow.
- **Phase 5A** — TTS persistence foundation, provider-neutral contracts, deterministic mock WAV, eligibility/cache helpers and backend tests.

Planned:
- **Phase 5B–5D** — Voice CRUD/mapping, generation API/worker/UI and optional VoxCPM2/ElevenLabs adapters. План: `docs/PHASE_5_PLAN.md`.
- **Phase 6** — Timing fit.
- **Phase 6A** — Selective audio routing.
- **Phase 7** — Outputs.
- **Phase 8** — Reliability and packaging.

## Требования

- Windows 11
- Node.js 22+
- npm 10+
- Python 3.13+
- FFmpeg и ffprobe, доступные в `PATH`

### FFmpeg / ffprobe на Windows

`ffprobe` нужен уже в Phase 1 для проверки загруженного видео, а `ffmpeg` нужен в Phase 2 для извлечения аудио. Без них upload может пройти, но первый `PROBE` job завершится ошибкой.

Установка через Chocolatey:

```powershell
choco install ffmpeg -y
```

Или через Winget:

```powershell
winget install Gyan.FFmpeg
```

Проверка после установки:

```powershell
ffmpeg -version
ffprobe -version
```

После установки перезапустите backend и worker, чтобы новые PATH-настройки подхватились процессами.

## Установка

Бэкенд:

```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item ..\..\.env.example .env
New-Item -ItemType Directory -Force data
python -m alembic upgrade head
```

Фронтенд:

```powershell
cd apps/web
npm install
npx playwright install chromium
```

## Запуск

Одна команда для локальной разработки:

```powershell
.\scripts\start-dev.ps1
```

С воркером:

```powershell
.\scripts\start-dev.ps1 -WithWorker
```

Бэкенд API:

```powershell
cd apps/api
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Воркер (Worker):

```powershell
cd apps/api
.\.venv\Scripts\Activate.ps1
python -m app.worker.main
```

Воркер постоянно опрашивает SQLite-очередь и обрабатывает `PROBE`, `TRANSCRIBE`, `DIARIZE` и `TRANSLATE` jobs. Остановить его можно через `Ctrl+C` или закрытием окна PowerShell.

Фронтенд:

```powershell
cd apps/web
npm run dev
```

Открыть `http://localhost:3000` или `http://127.0.0.1:3000`.

## Проверки

Бэкенд:

```powershell
cd apps/api
.\.venv\Scripts\Activate.ps1
python -m ruff check .
python -m mypy app tests
python -m pytest
```

Фронтенд:

```powershell
cd apps/web
npm run lint
npm run typecheck
npm run test
```

Дополнительный дымовой тест Playwright:

```powershell
cd apps/web
npm run test:e2e
```

## Известные примечания к фазам

### Фаза 0
- Команда `npm audit --omit=dev` сообщает о 2 умеренных уязвимостях через встроенный в Next.js PostCSS в `next@16.2.9`. В настоящее время npm предлагает путь даунгрейда, ломающий обратную совместимость, поэтому это документировано, а не применяется автоматически.
- Playwright может предупреждать о медленном доступе к файловой системе в каталоге `.next/dev`; это не приводит к сбою дымового теста.

### Фаза 1
- Upload принимает `multipart/form-data` с полем `file`, сохраняет файл в `data/projects/{project_id}/source/original.*` и создает `PROBE` job.
- `PROBE` job выполняется воркером через `ffprobe`; без запущенного воркера задача останется в статусе `QUEUED`.
- Из-за недоступности установки `python-multipart` в текущей среде multipart parsing реализован локально для одного поля `file`. Перед реальной загрузкой файлов до 2 ГБ parser нужно заменить на потоковый вариант или подключить `python-multipart`.

### Фаза 2 и 2.5
- Извлечение аудио сохраняет `working/asr.wav` (16kHz mono PCM) и `working/original_audio.wav` (48kHz stereo PCM).
- Suggest/validate API для разметки языковых блоков использует эвристику группировки raw-сегментов по языку с сохранением `manually_locked` блоков на повторных запусках.

### Фаза 3
- Диаризация запускается асинхронным SQLite job-ом `DIARIZE` только для испанских (`ES_DUB`) блоков.
- Результаты диаризации сохраняются в БД (`speakers`, `segments`) и в рабочие файлы (`working/diarization.json` и `working/segments.json`).
- Перебивания и наложения классифицируются как `NONE`, `SHORT_BACKCHANNEL` или `CONTENT_OVERLAP` (наложение речи, требующее ручной проверки, помечается флагом `review_required`).
- pyannote-адаптер является опциональным и загружается лениво. По умолчанию используется Mock-провайдер диаризации.

### Фаза 4
- `TRANSLATE` job обрабатывает только сегменты внутри `ES_DUB`; `RU_ORIGINAL` и `REVIEW` не переводятся.
- Повторный перевод не перезаписывает `approved=true` сегменты.
- Project glossary хранится в SQLite; `working/translations.json` и `working/segments.json` являются вторичными snapshot-файлами.
- `compact_translation` является только кандидатом, а `estimated_fit_ratio` — грубой текстовой оценкой. Подгонка аудио, `atempo` и duration measurement относятся к Phase 6.
- `TRANSLATION_PROVIDER=mock` остаётся default. `openai_compatible` включается опционально через backend `.env`.
- После перевода проект остаётся `READY_FOR_REVIEW`, пока пользователь вручную не проверит и не одобрит реплики.

## Локальные URL-адреса

- Фронтенд: `http://localhost:3000` или `http://127.0.0.1:3000`
- API health (проверка работоспособности): `http://127.0.0.1:8000/api/v1/health`
- API preflight (предварительная проверка): `http://127.0.0.1:8000/api/v1/preflight`
- Документация OpenAPI: `http://127.0.0.1:8000/docs`
