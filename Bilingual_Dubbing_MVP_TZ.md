# Техническое задание: Bilingual Dubbing MVP

## Changelog

### v2 — уточнение продуктовой цели
- Исходные видео рассматриваются как крупные языковые блоки, а не как постоянное смешение русского и испанского внутри одного разговора.
- `RU_ORIGINAL` блоки сохраняются в оригинале: без TTS, без ducking и без замены голоса.
- `ES_DUB` блоки дублируются на русский по спикерам.
- Перебивания описываются через overlap metadata и review gate.
- Основной целевой TTS — local-first `VoxCPM2Provider`; ElevenLabs остаётся optional fallback для отдельных сегментов.
- Phase 0, Phase 1, Phase 2, Phase 2.5, Phase 3 и Phase 4 уже реализованы. Phase 5 и дальше — planned.

---

## 0. Назначение документа

Этот документ предназначен для передачи coding-агенту. Агент должен реализовывать продукт поэтапно, не расширяя объём самостоятельно.

Приложение — локальный однопользовательский веб-инструмент для русско-испанских интервью. Оно должно автоматизировать распознавание, разделение спикеров, перевод испанских реплик, генерацию русской озвучки через ElevenLabs и сборку файлов для монтажа.

Главный принцип: **автоматизировать рутину, но не скрывать ошибки**. Сомнительные места должны попадать на проверку.

---

# 1. Контекст и проблема

Клиент создаёт YouTube-видео и интервью, где одновременно звучат русский и испанский языки.

Текущий ручной процесс:

1. распознать испанскую речь;
2. исправить ошибки распознавания;
3. перевести испанский на русский;
4. самостоятельно записать русскую озвучку;
5. вручную разместить записи по таймкодам;
6. проверить результат в CapCut.

Ролик может длиться до 30 минут. Полный автоматический дубляж через готовые сервисы слишком дорогой. Нужен бюджетный процесс, где локально выполняются распознавание и обработка, а ElevenLabs используется только для озвучивания подтверждённых испанских реплик.

---

# 2. Цель MVP

Пользователь должен иметь возможность:

1. загрузить видео;
2. получить расшифровку с таймкодами и спикерами;
3. увидеть язык каждой реплики;
4. исправить сомнительные фрагменты;
5. перевести только испанские реплики на русский;
6. назначить каждому спикеру существующий ElevenLabs voice ID;
7. подтвердить текст перед платной генерацией;
8. создать русскую озвучку по отдельным репликам;
9. перегенерировать одну реплику без повторной обработки всего ролика;
10. получить WAV, SRT и preview MP4.

MVP не обязан выдавать публикационно готовый ролик без проверки. Он должен создавать качественный черновик и сокращать ручную работу.

---

# 3. Целевой результат

Для каждого проекта приложение формирует:

- `dub_ru.wav` — отдельная русская TTS-дорожка с тишиной вне переводимых фрагментов;
- `subtitles_ru.srt` — полный русский файл субтитров;
- `preview_ru.mp4` — предварительное видео с русской закадровой озвучкой;
- `transcript.json` — структурированная расшифровка;
- `segments.csv` — таблица реплик;
- `review_required.csv` — список сомнительных реплик;
- `processing_report.json` — статистика обработки.

---

# 4. Границы MVP

## Входит

- локальный запуск;
- один пользователь;
- видео до 30 минут и 2 ГБ;
- русский и испанский языки;
- 1–6 спикеров;
- редактирование текста и таймкодов;
- ручное назначение голосов;
- ElevenLabs TTS;
- отдельная генерация по репликам;
- кэширование TTS;
- WAV, SRT, MP4 preview;
- восстановление после перезапуска.

## Не входит

- регистрация и авторизация;
- многопользовательский режим;
- облачный SaaS;
- оплаты;
- n8n;
- Google Drive и Telegram;
- автоматическая публикация на YouTube;
- lip-sync;
- полноценный видеоредактор;
- автоматическое клонирование голосов;
- CRM;
- перевод на другие языки;
- профессиональное удаление голоса из музыки;
- идеальная обработка перебиваний.

---

# 5. Основной пользовательский сценарий

1. Пользователь создаёт проект.
2. Загружает MP4, MOV, MKV или WEBM.
3. Указывает минимальное и максимальное количество спикеров.
4. Нажимает «Запустить анализ».
5. Приложение:
   - проверяет файл;
   - извлекает аудио;
   - распознаёт речь;
   - определяет спикеров;
   - создаёт редактируемые сегменты;
   - определяет язык;
   - переводит испанские сегменты.
6. Пользователь открывает редактор реплик.
7. Исправляет ошибки, mixed/unknown сегменты, имена, числа и термины.
8. Назначает каждому спикеру голос ElevenLabs.
9. Подтверждает реплики.
10. Приложение показывает оценку количества новых TTS-символов.
11. Пользователь запускает генерацию.
12. Приложение генерирует и подгоняет реплики по таймингам.
13. Пользователь слушает результат и перегенерирует отдельные фрагменты.
14. Приложение собирает итоговые файлы.

---

# 6. Технологический стек

## Frontend

- Next.js App Router;
- TypeScript strict;
- Tailwind CSS;
- shadcn/ui;
- SWR или React Query;
- HTML5 audio/video;
- polling статуса jobs каждые 2 секунды.

## Backend

- Python;
- FastAPI;
- Pydantic Settings;
- SQLAlchemy 2;
- Alembic;
- SQLite;
- отдельный Python worker;
- httpx.

## Media и ML

- FFmpeg и ffprobe;
- faster-whisper;
- pyannote.audio `speaker-diarization-community-1`;
- ElevenLabs Text-to-Speech API;
- внешний LLM API через заменяемый adapter.

## Quality

- Ruff;
- mypy или pyright;
- pytest;
- ESLint;
- Vitest;
- Playwright smoke test.

---

# 7. Целевая среда

Основная среда:

- Windows 11;
- NVIDIA RTX 3060 12 GB;
- локальный запуск;
- один worker;
- один тяжёлый GPU job одновременно.

Нужен CPU fallback с предупреждением о низкой скорости.

Приложение по умолчанию слушает только `127.0.0.1`.

---

# 8. Архитектура

```text
Browser
  |
  v
Next.js frontend
  |
  v
FastAPI REST API --------> SQLite
  |
  +----------------------> project filesystem
                               |
                               v
                         Python worker
                         |   |   |   |
                         |   |   |   +--> ElevenLabs API
                         |   |   +------> Translation LLM API
                         |   +----------> pyannote
                         +--------------> faster-whisper + FFmpeg
```

Тяжёлые операции запрещено выполнять внутри HTTP-запроса. Endpoint создаёт job и возвращает `202 Accepted`.

В MVP не использовать Redis, Celery и n8n.

---

# 9. Рекомендуемая структура репозитория

```text
/
├── apps/
│   ├── web/
│   │   ├── app/
│   │   ├── components/
│   │   ├── lib/
│   │   └── tests/
│   └── api/
│       ├── app/
│       │   ├── api/
│       │   ├── core/
│       │   ├── db/
│       │   ├── models/
│       │   ├── schemas/
│       │   ├── providers/
│       │   ├── processing/
│       │   ├── services/
│       │   └── worker/
│       ├── alembic/
│       └── tests/
├── data/
│   └── projects/
├── docs/
├── scripts/
├── .env.example
├── AGENTS.md
├── IMPLEMENTATION_STATUS.md
└── README.md
```

`data/` не коммитится.

---

# 10. Файловая структура проекта

```text
data/projects/{project_id}/
├── source/
│   └── original.mp4
├── working/
│   ├── probe.json
│   ├── asr.wav
│   ├── original_audio.wav
│   ├── words.json
│   ├── diarization.json
│   └── segments.json
├── tts/
│   └── {segment_id}/
│       ├── generation_001.mp3
│       ├── generation_001.wav
│       └── metadata_001.json
├── output/
│   ├── dub_ru.wav
│   ├── mixed_audio.wav
│   ├── subtitles_ru.srt
│   ├── preview_ru.mp4
│   ├── transcript.json
│   ├── segments.csv
│   ├── review_required.csv
│   └── processing_report.json
└── logs/
    └── project.log
```

---

# 11. Модель данных

## Project

- `id: UUID`
- `name: str`
- `status: ProjectStatus`
- `source_filename: str | null`
- `source_path: str | null`
- `duration_ms: int | null`
- `file_size_bytes: int | null`
- `expected_speakers_min: int`
- `expected_speakers_max: int`
- `ducking_level: float`, default `0.18`
- `created_at`
- `updated_at`
- `last_error: str | null`

## Job

- `id: UUID`
- `project_id: UUID`
- `type: JobType`
- `status: QUEUED | RUNNING | SUCCEEDED | FAILED | CANCELLED`
- `progress: int`
- `stage_message: str | null`
- `attempt: int`
- `payload_json`
- `result_json`
- `error_code`
- `error_message`
- `created_at`
- `started_at`
- `heartbeat_at`
- `finished_at`
- `cancel_requested: bool`

Job types:

- `PROBE`
- `TRANSCRIBE`
- `DIARIZE`
- `BUILD_SEGMENTS`
- `TRANSLATE`
- `GENERATE_TTS`
- `REGENERATE_SEGMENT`
- `RENDER_OUTPUTS`

## Speaker

- `id: UUID`
- `project_id: UUID`
- `label: str`, например `SPEAKER_00`
- `display_name: str`
- `default_voice_id: UUID | null`
- `sort_order: int`

## Voice

- `id: UUID`
- `display_name: str`
- `provider: elevenlabs`
- `external_voice_id: str`
- `notes: str | null`
- `created_at`

## Segment

- `id: UUID`
- `project_id: UUID`
- `index: int`
- `start_ms: int`
- `end_ms: int`
- `speaker_id: UUID | null`
- `detected_language: ru | es | mixed | unknown`
- `language_confidence: float | null`
- `source_text: str`
- `translated_text: str | null`
- `review_flags_json`
- `skip_tts: bool`
- `approved: bool`
- `voice_id: UUID | null`
- `active_tts_asset_id: UUID | null`
- `created_at`
- `updated_at`

## TTSAsset

- `id: UUID`
- `segment_id: UUID`
- `generation_number: int`
- `provider`
- `external_request_id: str | null`
- `model_id: str`
- `text_hash: str`
- `voice_external_id: str`
- `settings_json`
- `source_path`
- `wav_path`
- `duration_ms`
- `fit_ratio`
- `status`
- `created_at`

---

# 12. Состояния проекта

```text
EMPTY
UPLOADED
ANALYZING
READY_FOR_REVIEW
READY_FOR_TTS
GENERATING_TTS
READY_TO_RENDER
RENDERING
COMPLETED
FAILED
```

Состояние вычисляется backend из данных и jobs. Frontend не устанавливает его напрямую.

---

# 13. Provider interfaces

Нужно изолировать внешние и ML-компоненты.

```python
class TranscriptionProvider(Protocol):
    def transcribe(self, audio_path: Path, settings: TranscriptionSettings) -> TranscriptResult:
        ...

class DiarizationProvider(Protocol):
    def diarize(self, audio_path: Path, settings: DiarizationSettings) -> DiarizationResult:
        ...

class TranslationProvider(Protocol):
    async def classify_and_translate(
        self,
        segments: list[TranslationInput],
        glossary: dict[str, str],
    ) -> list[TranslationOutput]:
        ...

    async def shorten(self, request: ShortenRequest) -> str:
        ...

class TTSProvider(Protocol):
    async def synthesize(self, request: TTSRequest) -> TTSResult:
        ...
```

Для тестов обязательны mock implementations.

---

# 14. API

Префикс: `/api/v1`.

## Projects

- `POST /projects`
- `GET /projects`
- `GET /projects/{project_id}`
- `DELETE /projects/{project_id}`
- `POST /projects/{project_id}/upload`
- `POST /projects/{project_id}/analyze`
- `POST /projects/{project_id}/translate`
- `POST /projects/{project_id}/generate-tts`
- `POST /projects/{project_id}/render`
- `GET /projects/{project_id}/outputs`

## Jobs

- `GET /projects/{project_id}/jobs`
- `GET /jobs/{job_id}`
- `POST /jobs/{job_id}/cancel`
- `POST /jobs/{job_id}/retry`

## Segments

- `GET /projects/{project_id}/segments`
- `PATCH /segments/{segment_id}`
- `POST /segments/bulk-update`
- `POST /segments/{segment_id}/translate`
- `POST /segments/{segment_id}/generate`
- `POST /segments/{segment_id}/activate-tts/{tts_asset_id}`
- `GET /segments/{segment_id}/audio/source`
- `GET /segments/{segment_id}/audio/tts`

## Speakers и voices

- `GET /projects/{project_id}/speakers`
- `PATCH /speakers/{speaker_id}`
- `GET /voices`
- `POST /voices`
- `PATCH /voices/{voice_id}`
- `DELETE /voices/{voice_id}`

Файлы отдаются только по ID. Запрещено принимать произвольные filesystem paths от frontend.

---

# 15. Очередь jobs

В MVP очередь хранится в SQLite.

Worker:

1. начинает `BEGIN IMMEDIATE`;
2. выбирает старейший `QUEUED` job;
3. переводит в `RUNNING`;
4. записывает `started_at` и `heartbeat_at`;
5. выполняет задачу;
6. обновляет progress;
7. завершает `SUCCEEDED` или `FAILED`.

При старте worker зависшие jobs без heartbeat старше TTL переводятся в recoverable failed или снова в queued.

Один worker выполняет один GPU job одновременно.

---

# 16. Upload и проверка файла

- upload через `multipart/form-data`;
- потоковая запись на диск;
- временное имя до завершения;
- максимальный размер 2 ГБ;
- проверка расширения и MIME;
- обязательный ffprobe;
- максимум 1800 секунд;
- минимум один audio stream;
- атомарное перемещение в `source/`;
- очистка incomplete upload.

При ошибке пользователь получает понятное сообщение, а не traceback.

---

# 17. Pipeline обработки

## 17.1 Probe

Получить:

- контейнер;
- duration;
- file size;
- video stream;
- audio streams;
- sample rate;
- channels.

## 17.2 Извлечение аудио

Создать:

### ASR audio

- PCM 16-bit;
- mono;
- 16 kHz;
- `working/asr.wav`.

### Original audio

- stereo при наличии stereo;
- 48 kHz или исходная частота;
- `working/original_audio.wav`.

## 17.3 Транскрипция

Использовать faster-whisper:

- модель по умолчанию `large-v3`;
- `multilingual=True`;
- `word_timestamps=True`;
- `vad_filter=True`;
- `condition_on_previous_text=False`;
- GPU `float16` или `int8_float16`;
- CPU `int8`.

Не фиксировать один язык для всего файла.

Сохранять words, segments, probabilities, model и settings.

## 17.4 Diarization

Использовать pyannote `speaker-diarization-community-1`.

Требуется:

- Hugging Face read token;
- принято соглашение модели;
- min/max speakers из проекта;
- exclusive diarization при доступности;
- fallback на regular diarization.

Diarization даёт только условные метки, а не реальные имена.

## 17.5 Объединение слов со спикерами

Каждому word назначить speaker с максимальным временным пересечением.

Если соответствие не найдено:

- попробовать ближайший интервал в малом окне;
- иначе speaker = null;
- флаг `NO_SPEAKER_MATCH`.

## 17.6 Построение сегментов

Объединять соседние слова, если:

- speaker одинаковый;
- пауза не более 700 мс;
- длительность не более 12 секунд;
- текст не более 220 символов.

Разбивать при:

- смене speaker;
- большой паузе;
- сильной пунктуационной границе;
- превышении лимитов;
- overlap.

## 17.7 Определение языка

Статусы:

- `ru`
- `es`
- `mixed`
- `unknown`

Алгоритм:

1. посчитать долю кириллицы и латиницы;
2. отправить сегменты в LLM batch на классификацию;
3. сверить эвристику и ответ модели;
4. при конфликте поставить `unknown`;
5. полноценные фразы на двух языках — `mixed`;
6. реплики до трёх слов — flag `SHORT_LANGUAGE_SAMPLE`.

Названия брендов латиницей внутри русского предложения не должны автоматически создавать `mixed`.

## 17.8 Перевод

Переводить только `es`.

LLM получает:

- текущий сегмент;
- предыдущий и следующий;
- имя speaker;
- target duration;
- glossary;
- правила разговорного русского.

Требования к переводу:

- естественный русский;
- сохранение фактов, имён и чисел;
- не добавлять информацию;
- учитывать строительную терминологию;
- стремиться поместиться в тайминг;
- строгий JSON output.

Пример ответа:

```json
[
  {
    "segment_id": "uuid",
    "language": "es",
    "language_confidence": 0.98,
    "translation": "Мы начали работы в марте.",
    "needs_review": false,
    "flags": []
  }
]
```

Ответ валидируется Pydantic. Свободный текст запрещён.

---

# 18. Review flags

Минимальный набор:

- `LOW_ASR_CONFIDENCE`
- `NO_SPEAKER_MATCH`
- `SHORT_LANGUAGE_SAMPLE`
- `LANGUAGE_CONFLICT`
- `MIXED_LANGUAGE`
- `OVERLAPPING_SPEECH`
- `CONTAINS_NUMBER`
- `POSSIBLE_NAME_OR_ADDRESS`
- `LONG_SEGMENT`
- `VERY_SHORT_SEGMENT`
- `TRANSLATION_TOO_LONG`
- `TTS_TOO_LONG`
- `TTS_GENERATION_FAILED`

Critical flags блокируют массовое auto-approval:

- `NO_SPEAKER_MATCH`
- `LANGUAGE_CONFLICT`
- `MIXED_LANGUAGE`
- `OVERLAPPING_SPEECH`
- `TTS_GENERATION_FAILED`

---

# 19. Human review gate

До ElevenLabs пользователь обязан:

- исправить critical flags;
- назначить голос каждому переводимому speaker;
- подтвердить translation;
- явно пометить сегмент `skip_tts`, если он не должен озвучиваться.

Изменение source text или translation:

- снимает `approved`;
- помечает текущий TTS как stale;
- не удаляет старый аудиофайл.

---

# 20. ElevenLabs TTS

Использовать Text-to-Speech endpoint по `voice_id`.

Параметры:

- `text`;
- `model_id` из env;
- `language_code = ru`;
- `voice_settings`;
- `previous_text`;
- `next_text`.

Каждый сегмент генерируется отдельно.

## Кэш

```text
sha256(provider + voice_id + model_id + normalized_text + normalized_settings)
```

При cache hit внешний API не вызывается.

## Защита бюджета

Перед batch generation показать:

- число сегментов;
- число символов;
- cache hits;
- число новых запросов.

По умолчанию максимум две автоматические платные генерации на сегмент.

---

# 21. Подгонка по времени

```text
target = end_ms - start_ms
generated = tts_duration_ms
ratio = generated / target
```

## `ratio <= 1.0`

- не замедлять;
- добавить тишину после реплики.

## `1.0 < ratio <= 1.10`

- применить FFmpeg `atempo`;
- максимум auto atempo 1.10.

## `1.10 < ratio <= 1.35`

- один раз запросить LLM сокращение;
- перегенерировать;
- повторить измерение;
- не превышать лимит платных попыток.

## `ratio > 1.35`

- не ускорять агрессивно;
- поставить `TTS_TOO_LONG`;
- передать человеку.

Все версии TTS сохраняются. Пользователь выбирает активную.

---

# 22. Сборка аудио и preview

## dub_ru.wav

Создать silent track длиной исходного ролика. Каждую активную TTS-реплику разместить по start_ms. Добавить fade-in/fade-out 50–100 мс.

При overlap:

- не собирать молча;
- показать critical warning;
- потребовать исправить таймкод или явно разрешить overlap.

## preview

Режим закадровой озвучки:

- вне Spanish intervals original gain = 1.0;
- внутри Spanish intervals original gain = `ducking_level`, default 0.18;
- сверху TTS;
- короткие fades на границах.

Важно: если музыка и голос находятся на одной дорожке, приглушается весь оригинальный звук. Preview — черновик, а `dub_ru.wav` предназначен для финального монтажа.

---

# 23. SRT

- `ru` → исправленный source text;
- `es` → approved translation;
- `mixed/unknown` не считать готовыми без ручного подтверждения;
- не допускать пересекающихся таймкодов;
- использовать UTF-8.

---

# 24. UI

## Маршруты

```text
/                         список проектов
/projects/new             создание
/projects/{id}            обзор и pipeline
/projects/{id}/review     редактор реплик
/projects/{id}/voices     спикеры и голоса
/projects/{id}/results    результаты
/settings                 диагностика
```

## Проекты

Карточка:

- название;
- файл;
- продолжительность;
- статус;
- дата обновления;
- количество проблемных реплик.

## Обзор проекта

Показать стадии:

```text
Загрузка → Аудио → Расшифровка → Спикеры → Перевод → Озвучка → Сборка
```

Для каждой:

- status;
- progress;
- elapsed time;
- error;
- retry.

## Редактор реплик

Колонки:

- №;
- время;
- play;
- speaker;
- язык;
- source text;
- translation;
- duration;
- flags;
- status;
- checkbox.

Фильтры:

- все;
- Spanish;
- Russian;
- mixed/unknown;
- требуют проверки;
- не подтверждены;
- TTS отсутствует;
- TTS error.

Bulk actions:

- подтвердить;
- снять подтверждение;
- перевести;
- skip TTS;
- изменить speaker;
- изменить язык;
- назначить voice;
- сгенерировать TTS.

## Voices

Для каждого speaker:

- системная метка;
- display name;
- source audio sample;
- default ElevenLabs voice;
- количество реплик.

Voice form:

- название;
- ElevenLabs voice ID;
- заметка;
- тестовая фраза;
- проверить голос.

## Results

- preview player;
- warnings;
- processing statistics;
- TTS characters;
- download buttons;
- rebuild button.

## Settings

Показывать только статус:

- backend;
- CUDA;
- FFmpeg;
- Hugging Face token;
- diarization model;
- ElevenLabs;
- Translation provider;
- data directory.

Не показывать значения секретов.

---

# 25. Ошибки

Формат:

```json
{
  "error": {
    "code": "ELEVENLABS_RATE_LIMIT",
    "message": "ElevenLabs временно ограничил количество запросов.",
    "recoverable": true,
    "details": {}
  }
}
```

Не возвращать traceback в UI.

Ошибка одного TTS-сегмента не должна отменять готовые сегменты.

---

# 26. Логирование

Структурированные поля:

- project_id;
- job_id;
- stage;
- elapsed_ms;
- provider;
- retry_count;
- error_code.

API keys никогда не логируются. Полный текст интервью не должен попадать в общий application log.

---

# 27. Безопасность и приватность

- secrets только в backend `.env`;
- `.env` в `.gitignore`;
- bind по умолчанию 127.0.0.1;
- project file access только через ID;
- проверка path traversal;
- кнопка удаления проекта с подтверждением;
- никакого автоматического voice cloning;
- пользователь самостоятельно подтверждает наличие прав на используемые голоса.

---

# 28. Тесты

## Backend unit

- segment grouping;
- word-speaker matching;
- language heuristics;
- review flags;
- TTS cache key;
- timing fit;
- SRT generation;
- job state transitions.

## Backend integration

- upload;
- invalid media;
- project CRUD;
- job creation;
- segment update;
- mock translation;
- mock TTS;
- render with generated fixtures.

## Frontend

- project creation form;
- status polling;
- segment editing;
- filters;
- approval reset;
- error states.

## E2E smoke

На коротком тестовом видео:

```text
create → upload → analyze with mocks → review → generate with mocks → render → download
```

---

# 29. План реализации

## Phase 0. Каркас

- monorepo;
- Next.js;
- FastAPI;
- SQLAlchemy/Alembic/SQLite;
- health/preflight;
- worker skeleton;
- lint/type/tests;
- Windows README.

Готово, если frontend, backend, migration и worker запускаются, а проверки проходят.

## Phase 1. Проекты, upload, jobs

- CRUD;
- upload;
- ffprobe;
- filesystem layout;
- DB queue;
- polling UI.

## Phase 2. Аудио и транскрипция

- FFmpeg extraction;
- faster-whisper adapter;
- GPU/CPU detection;
- raw words и segments.

## Phase 3. Diarization и редактор (Реализовано)

- pyannote adapter (поддержка CUDA, ленивый импорт, плавный fallback при отсутствии HF_TOKEN);
- MockDiarizationProvider для тестов и локального запуска без тяжелых моделей;
- speaker assignment (пословное сопоставление спикеров из диаризации с транскрипцией);
- classification перекрытий (NONE, SHORT_BACKCHANNEL, CONTENT_OVERLAP) и выставление флага review_required для сложных наложений;
- базовый UI редактора спикеров и реплик (переименование, смена спикера, редактирование текста, сохранение в БД).

## Phase 4. Язык и перевод (Реализовано)

- TranslationProvider;
- strict JSON;
- glossary;
- ru/es/mixed/unknown;
- approval flow.

Первая полезная демо-версия:

```text
Upload → transcript → speakers → language → translation → review
```

## Phase 5. Voices и ElevenLabs

- Voice CRUD;
- speaker mapping;
- TTS adapter;
- cache;
- cost preview;
- generation history.

## Phase 6. Timing fit

- duration measurement;
- atempo;
- automatic shortening;
- limits;
- review flags.

## Phase 7. Outputs

- dub WAV;
- mixed preview;
- SRT;
- JSON/CSV;
- results screen.

## Phase 8. Надёжность

- stale jobs recovery;
- cleanup;
- packaging;
- Windows setup;
- smoke test;
- diagnostics.

---

# 30. Финальные критерии приёмки

MVP готов, если на реальном русско-испанском ролике пользователь может:

1. загрузить видео до 30 минут;
2. получить редактируемую расшифровку;
3. увидеть speakers и languages;
4. исправить mixed/unknown и ошибки;
5. получить Spanish → Russian translation;
6. назначить existing ElevenLabs voice IDs;
7. подтвердить реплики;
8. создать TTS только для Spanish;
9. перегенерировать одну реплику;
10. скачать WAV, SRT и preview;
11. перезапустить приложение без потери проекта.

---

# 31. Ключевые риски

## Multilingual ASR

Русский и испанский могут переключаться быстро. Требуется `multilingual=True`, текстовая проверка языка и обязательный статус `mixed/unknown`.

## Diarization

Diarization не знает имён и ошибается при перебиваниях. Пользователь должен иметь возможность менять speaker.

## Overlap

Open-source модели плохо обрабатывают одновременную речь. Такие сегменты всегда требуют ручной проверки.

## CUDA compatibility

Версии ML-зависимостей фиксируются. Нужен preflight и CPU fallback.

## TTS budget

Требуются кэш, cost preview, лимит повторных генераций и human review до API-вызова.

## Preview audio

Без source separation приглушается весь оригинальный звук, включая музыку. Поэтому отдельный WAV является главным результатом для монтажа.

---

# 32. Переменные окружения

```dotenv
APP_ENV=development
APP_HOST=127.0.0.1
APP_PORT=8000
WEB_ORIGIN=http://localhost:3000
DATA_DIR=./data
DATABASE_URL=sqlite:///./data/app.db
LOG_LEVEL=INFO

WORKER_POLL_SECONDS=2
STALE_JOB_TTL_SECONDS=900
MAX_CONCURRENT_GPU_JOBS=1

FFMPEG_PATH=ffmpeg
FFPROBE_PATH=ffprobe
MAX_UPLOAD_BYTES=2147483648
MAX_VIDEO_DURATION_SECONDS=1800

ASR_PROVIDER=faster_whisper
ASR_MODEL=large-v3
ASR_DEVICE=auto
ASR_COMPUTE_TYPE=auto
ASR_BATCH_SIZE=8

DIARIZATION_PROVIDER=pyannote
HF_TOKEN=
DIARIZATION_MODEL=pyannote/speaker-diarization-community-1

TRANSLATION_PROVIDER=openai_compatible
LLM_BASE_URL=
LLM_API_KEY=
LLM_MODEL=
LLM_TIMEOUT_SECONDS=120

ELEVENLABS_API_KEY=
ELEVENLABS_BASE_URL=https://api.elevenlabs.io
ELEVENLABS_MODEL_ID=eleven_multilingual_v2
ELEVENLABS_OUTPUT_FORMAT=mp3_44100_128
ELEVENLABS_MAX_RETRIES=3

DEFAULT_DUCKING_LEVEL=0.18
MAX_AUTO_TTS_GENERATIONS_PER_SEGMENT=2
MAX_AUTO_ATEMPO=1.10
```

---

# 33. Обязательные инструкции coding-агенту

1. Не реализовывать всё одним большим PR.
2. Перед каждой фазой показать план и список файлов.
3. Реализовывать только текущую фазу.
4. После фазы запускать lint, type-check и tests.
5. Вести `IMPLEMENTATION_STATUS.md`.
6. Не добавлять auth, Redis, Celery, n8n, cloud или Docker orchestration без отдельного решения.
7. Все внешние integrations закрывать adapters.
8. Для каждого adapter создать mock.
9. Не хранить secrets во frontend.
10. UI на русском, код и API-поля на английском.
11. Версии зависимостей фиксировать lock-файлами.
12. При изменении API проверять официальную документацию, а не угадывать параметры.
13. Не переходить к следующей фазе автоматически.

---

# 34. Стартовый промпт coding-агенту

```text
Ты реализуешь локальный MVP веб-приложения для русско-испанского AI-дубляжа.

Прочитай целиком файл Bilingual_Dubbing_MVP_TZ.md.

Сейчас выполни только Phase 0: Каркас.

Перед изменениями:
1. кратко перескажи продуктовую задачу;
2. покажи repository tree;
3. предложи конкретные версии зависимостей и проверь их совместимость;
4. перечисли создаваемые файлы;
5. покажи команды запуска на Windows.

Требования Phase 0:
- frontend: Next.js App Router, TypeScript strict, Tailwind, shadcn/ui;
- backend: FastAPI, SQLAlchemy, Alembic, SQLite;
- отдельный worker skeleton;
- provider interfaces и mocks без реальных ML/API integrations;
- health и preflight endpoints;
- .env.example;
- IMPLEMENTATION_STATUS.md;
- lint, type-check, tests;
- точный README для Windows;
- никаких auth, Redis, Celery, n8n, cloud и платёжных функций.

После реализации запусти все проверки, покажи результаты и остановись. Не начинай Phase 1 без отдельной команды.
```

---

# 35. Официальные источники для проверки перед реализацией

- Next.js self-hosting: https://nextjs.org/docs/app/guides/self-hosting
- FastAPI file uploads: https://fastapi.tiangolo.com/tutorial/request-files/
- FastAPI background tasks: https://fastapi.tiangolo.com/tutorial/background-tasks/
- faster-whisper: https://github.com/SYSTRAN/faster-whisper
- WhisperX limitations: https://github.com/m-bain/whisperX
- pyannote.audio: https://github.com/pyannote/pyannote-audio
- ElevenLabs TTS API: https://elevenlabs.io/docs/api-reference/text-to-speech/convert
- FFmpeg docs: https://ffmpeg.org/documentation.html
