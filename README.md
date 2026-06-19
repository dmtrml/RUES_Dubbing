# Bilingual Dubbing MVP

Локальное веб-приложение MVP для русско-испанского дубляжа интервью. Оно разработано для автоматизации рутинной обработки, сохраняя сомнительные сегменты видимыми для проверки человеком.

## Текущая фаза

Текущая работа — Фаза 0: скелет проекта. Реальные ASR (распознавание речи), диаризация (разделение спикеров), перевод, ElevenLabs TTS (синтез речи), загрузка, рендеринг и обработка медиафайлов еще не реализованы.

## Требования

- Windows 11
- Node.js 22+
- npm 10+
- Python 3.13+
- FFmpeg и ffprobe, доступные в `PATH` для последующих фаз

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

В Фазе 1 воркер постоянно опрашивает SQLite-очередь и обрабатывает `PROBE` jobs. Остановить его можно через `Ctrl+C` или закрытием окна PowerShell.

Фронтенд:

```powershell
cd apps/web
npm run dev
```

Открыть `http://localhost:3000`.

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

## Известные примечания к Фазе 0

- Команда `npm audit --omit=dev` сообщает о 2 умеренных уязвимостях через встроенный в Next.js PostCSS в `next@16.2.9`. В настоящее время npm предлагает путь даунгрейда, ломающий обратную совместимость, поэтому это документировано, а не применяется автоматически.
- Playwright может предупреждать о медленном доступе к файловой системе в каталоге `.next/dev`; это не приводит к сбою дымового теста.

## Известные примечания к Фазе 1

- Upload принимает `multipart/form-data` с полем `file`, сохраняет файл в `data/projects/{project_id}/source/original.*` и создает `PROBE` job.
- `PROBE` job выполняется воркером через `ffprobe`; без запущенного воркера задача останется в статусе `QUEUED`.
- Из-за недоступности установки `python-multipart` в текущей среде multipart parsing реализован локально для одного поля `file`. Перед реальной загрузкой файлов до 2 ГБ parser нужно заменить на потоковый вариант или подключить `python-multipart`.

## Локальные URL-адреса

- Фронтенд: `http://localhost:3000`
- API health (проверка работоспособности): `http://127.0.0.1:8000/api/v1/health`
- API preflight (предварительная проверка): `http://127.0.0.1:8000/api/v1/preflight`
- Документация OpenAPI: `http://127.0.0.1:8000/docs`
