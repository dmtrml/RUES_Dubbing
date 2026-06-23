"use client";

import {
  Activity,
  CheckCircle2,
  Database,
  FileVideo,
  Languages,
  Lock,
  Plus,
  Save,
  Server,
  Trash2,
  Unlock,
  Users,
  Wand2,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState, useTransition } from "react";

import { PipelineSteps } from "@/components/pipeline-steps";
import { StatusPill } from "@/components/status-pill";
import { Button } from "@/components/ui/button";
import { blockModeLabels, createReviewBlock, toBlockWrite } from "@/lib/blocks";
import { canApproveSegment, estimatedFitState } from "@/lib/translation";
import {
  analyzeProject,
  type ApiHealth,
  type ApiPreflight,
  type BlockValidationResult,
  createProject,
  deleteProject,
  diarizeProject,
  getApiPreflight,
  type GlossaryTerm,
  type Job,
  listProjectBlocks,
  listProjectGlossary,
  listProjectJobs,
  listProjects,
  listProjectSegments,
  listProjectSpeakers,
  type MediaBlock,
  type Project,
  saveProjectBlocks,
  saveProjectGlossary,
  saveProjectSegments,
  saveProjectSpeakers,
  type Segment,
  type Speaker,
  suggestProjectBlocks,
  translateProject,
  uploadProjectSource,
  validateProjectBlocks,
} from "@/lib/api";

const statusLabels: Record<string, string> = {
  EMPTY: "Пустой",
  UPLOADED: "Загружен",
  ANALYZING: "Анализ",
  READY_FOR_REVIEW: "Проверка",
  READY_FOR_TTS: "Готов к TTS",
  GENERATING_TTS: "Озвучка",
  READY_TO_RENDER: "Готов к сборке",
  RENDERING: "Сборка",
  COMPLETED: "Готов",
  FAILED: "Ошибка",
};

const pipelineLabels = [
  "Загрузка",
  "Аудио",
  "Расшифровка",
  "Блоки",
  "Спикеры",
  "Перевод",
  "Озвучка",
  "Сборка",
];

const blockModes = ["RU_ORIGINAL", "ES_DUB", "REVIEW"];

function formatDate(value: string) {
  return new Intl.DateTimeFormat("ru", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatDuration(durationMs: number | null) {
  if (durationMs === null) {
    return "-";
  }

  const totalSeconds = Math.round(durationMs / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

function formatBytes(bytes: number | null) {
  if (bytes === null) {
    return "-";
  }
  if (bytes < 1024 * 1024) {
    return `${Math.round(bytes / 1024)} КБ`;
  }
  return `${(bytes / 1024 / 1024).toFixed(1)} МБ`;
}

function getProjectTone(status: string) {
  if (status === "FAILED") {
    return "warning" as const;
  }
  if (status === "UPLOADED" || status === "READY_FOR_REVIEW" || status === "COMPLETED") {
    return "success" as const;
  }
  return "neutral" as const;
}

function buildPipeline(status: string, activeJobType?: string) {
  const jobActiveIndex =
    activeJobType === "PROBE"
      ? 1
      : activeJobType === "TRANSCRIBE"
        ? 2
        : activeJobType === "DIARIZE"
          ? 4
          : activeJobType === "TRANSLATE"
            ? 5
            : null;
  const activeIndex =
    jobActiveIndex ??
    (status === "EMPTY"
      ? 0
      : status === "UPLOADED"
        ? 1
        : status === "ANALYZING"
          ? 2
          : status === "READY_FOR_REVIEW"
            ? 3
            : status === "FAILED"
              ? 0
              : 3);

  return pipelineLabels.map((label, index) => ({
    label,
    status:
      index < activeIndex ? ("done" as const) : index === activeIndex ? ("active" as const) : ("pending" as const),
  }));
}

function languageForMode(mode: string) {
  if (mode === "RU_ORIGINAL") {
    return "ru";
  }
  if (mode === "ES_DUB") {
    return "es";
  }
  return "unknown";
}

function validationTone(validation: BlockValidationResult | null) {
  if (!validation) {
    return "neutral" as const;
  }
  return validation.ok ? ("success" as const) : ("warning" as const);
}

function isActiveJob(job: Job) {
  return job.status === "QUEUED" || job.status === "RUNNING";
}

function hasSucceededJob(jobs: Job[], type: string) {
  return jobs.some((job) => job.type === type && job.status === "SUCCEEDED");
}

export function ProjectDashboard({
  initialHealth,
  initialPreflight,
}: {
  initialHealth: ApiHealth;
  initialPreflight: ApiPreflight;
}) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [blocks, setBlocks] = useState<MediaBlock[]>([]);
  const [validation, setValidation] = useState<BlockValidationResult | null>(null);
  const [preflight, setPreflight] = useState<ApiPreflight>(initialPreflight);
  const [blockMessage, setBlockMessage] = useState<string | null>(null);
  const [projectName, setProjectName] = useState("");
  const [speakerMin, setSpeakerMin] = useState(1);
  const [speakerMax, setSpeakerMax] = useState(6);
  const [error, setError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

  const [speakers, setSpeakers] = useState<Speaker[]>([]);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [glossary, setGlossary] = useState<GlossaryTerm[]>([]);
  const [speakerMessage, setSpeakerMessage] = useState<string | null>(null);
  const [segmentMessage, setSegmentMessage] = useState<string | null>(null);
  const [translationMessage, setTranslationMessage] = useState<string | null>(null);
  const [glossaryMessage, setGlossaryMessage] = useState<string | null>(null);
  const wasDiarizeActive = useRef(false);
  const wasTranslateActive = useRef(false);

  const selectedProject = useMemo(
    () => projects.find((project) => project.id === selectedProjectId) ?? projects[0] ?? null,
    [projects, selectedProjectId],
  );
  const visibleJobs = selectedProject ? jobs : [];
  const activeJob = visibleJobs.find(isActiveJob) ?? null;
  const highlightedJob =
    activeJob ?? (visibleJobs[0]?.status === "FAILED" ? visibleJobs[0] : null);
  const ffmpegCheck = preflight.checks.find((check) => check.name === "ffmpeg");
  const ffprobeCheck = preflight.checks.find((check) => check.name === "ffprobe");
  const mediaToolsReady = ffmpegCheck?.ok === true && ffprobeCheck?.ok === true;
  const mediaToolsMessage = mediaToolsReady
    ? "FFmpeg и ffprobe доступны."
    : "Нужны FFmpeg и ffprobe: без них видео загрузится, но анализ и транскрипция не запустятся.";
  const uploadDisabled = !selectedProject || isPending || !mediaToolsReady;
  const transcriptionReady =
    selectedProject?.status === "READY_FOR_REVIEW" ||
    selectedProject?.status === "READY_FOR_TTS" ||
    selectedProject?.status === "GENERATING_TTS" ||
    selectedProject?.status === "READY_TO_RENDER" ||
    selectedProject?.status === "RENDERING" ||
    selectedProject?.status === "COMPLETED" ||
    hasSucceededJob(visibleJobs, "TRANSCRIBE");
  const suggestDisabled = !selectedProject || isPending || !transcriptionReady;
  const suggestTitle = !selectedProject
    ? "Выбери проект."
    : transcriptionReady
      ? "Предложить языковые блоки."
      : "Сначала нажми «Расшифровать» и дождись завершения TRANSCRIBE.";
  const hasEsDubBlock = blocks.some((block) => block.mode === "ES_DUB");
  const translationDisabled = !selectedProject || isPending || segments.length === 0 || !hasEsDubBlock;
  const translationTitle = !selectedProject
    ? "Выбери проект."
    : segments.length === 0
      ? "Сначала раздели проект по спикерам."
      : hasEsDubBlock
        ? "Перевести испанские реплики."
        : "Нужен хотя бы один блок ES_DUB. Измени тип блока, сохрани и снова раздели по спикерам.";

  async function refreshProjects() {
    const nextProjects = await listProjects();
    setProjects(nextProjects);
    setSelectedProjectId((current) => current ?? nextProjects[0]?.id ?? null);
  }

  async function refreshJobs(projectId: string) {
    setJobs(await listProjectJobs(projectId));
  }

  async function refreshBlocks(projectId: string) {
    setBlocks(await listProjectBlocks(projectId));
  }

  async function refreshGlossary(projectId: string) {
    setGlossary(await listProjectGlossary(projectId));
  }

  async function refreshDiarization(projectId: string) {
    try {
      const spks = await listProjectSpeakers(projectId);
      setSpeakers(spks);
      const segs = await listProjectSegments(projectId);
      setSegments(segs);
    } catch {
      setSpeakers([]);
      setSegments([]);
    }
  }

  async function refreshPreflight() {
    setPreflight(await getApiPreflight());
  }

  useEffect(() => {
    const timer = window.setTimeout(() => {
      refreshProjects().catch((caught: unknown) => {
        setError(caught instanceof Error ? caught.message : "Не удалось загрузить проекты.");
      });
    }, 0);

    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    if (!selectedProject?.id) {
      return;
    }

    const initialTimer = window.setTimeout(() => {
      refreshJobs(selectedProject.id).catch(() => undefined);
      refreshBlocks(selectedProject.id).catch(() => undefined);
      refreshDiarization(selectedProject.id).catch(() => undefined);
      refreshGlossary(selectedProject.id).catch(() => undefined);
    }, 0);
    const timer = window.setInterval(async () => {
      try {
        const nextJobs = await listProjectJobs(selectedProject.id);
        setJobs(nextJobs);
        await refreshProjects();
        const hasActiveDiarize = nextJobs.some(
          (j) => j.type === "DIARIZE" && (j.status === "QUEUED" || j.status === "RUNNING")
        );
        if (hasActiveDiarize) {
          wasDiarizeActive.current = true;
          await refreshDiarization(selectedProject.id);
        } else if (wasDiarizeActive.current) {
          wasDiarizeActive.current = false;
          await refreshDiarization(selectedProject.id);
        }

        const latestTranslateJob = nextJobs.find((job) => job.type === "TRANSLATE");
        const hasActiveTranslate = nextJobs.some(
          (j) => j.type === "TRANSLATE" && (j.status === "QUEUED" || j.status === "RUNNING"),
        );
        if (hasActiveTranslate) {
          wasTranslateActive.current = true;
        } else if (wasTranslateActive.current) {
          wasTranslateActive.current = false;
          await refreshDiarization(selectedProject.id);
          setTranslationMessage(
            latestTranslateJob?.status === "FAILED"
              ? latestTranslateJob.error_message ?? "Перевод завершился ошибкой."
              : "Перевод завершён. Проверьте и одобрите реплики.",
          );
        }
      } catch {
        // ignore
      }
    }, 2000);

    return () => {
      window.clearTimeout(initialTimer);
      window.clearInterval(timer);
    };
  }, [selectedProject?.id]);

  function submitProject(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    startTransition(async () => {
      try {
        const project = await createProject({
          name: projectName.trim(),
          expected_speakers_min: speakerMin,
          expected_speakers_max: speakerMax,
        });
        setProjectName("");
        await refreshProjects();
        setSelectedProjectId(project.id);
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Не удалось создать проект.");
      }
    });
  }

  function uploadFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file || !selectedProject) {
      return;
    }
    if (!mediaToolsReady) {
      setError("Сначала установите FFmpeg и ffprobe, затем обновите диагностику.");
      event.target.value = "";
      return;
    }

    setError(null);
    startTransition(async () => {
      try {
        await uploadProjectSource(selectedProject.id, file);
        await refreshProjects();
        await refreshJobs(selectedProject.id);
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Не удалось загрузить файл.");
      } finally {
        event.target.value = "";
      }
    });
  }

  function removeProject(projectId: string) {
    setError(null);
    startTransition(async () => {
      try {
        await deleteProject(projectId);
        setSelectedProjectId(null);
        await refreshProjects();
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Не удалось удалить проект.");
      }
    });
  }

  function startAnalysis() {
    if (!selectedProject) {
      return;
    }
    if (!mediaToolsReady) {
      setError("Сначала установите FFmpeg и ffprobe, затем обновите диагностику.");
      return;
    }

    setError(null);
    startTransition(async () => {
      try {
        await analyzeProject(selectedProject.id);
        await refreshProjects();
        await refreshJobs(selectedProject.id);
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Не удалось запустить транскрипцию.");
      }
    });
  }

  function suggestBlocks() {
    if (!selectedProject) {
      return;
    }
    if (!transcriptionReady) {
      setBlockMessage("Сначала нажми «Расшифровать» и дождись завершения TRANSCRIBE.");
      return;
    }

    setBlockMessage(null);
    setValidation(null);
    startTransition(async () => {
      try {
        const nextBlocks = await suggestProjectBlocks(selectedProject.id);
        setBlocks(nextBlocks);
        setBlockMessage("Блоки предложены. Проверь границы и сохрани правки.");
      } catch (caught) {
        setBlockMessage(caught instanceof Error ? caught.message : "Не удалось предложить блоки.");
      }
    });
  }

  function validateBlocks() {
    if (!selectedProject) {
      return;
    }

    startTransition(async () => {
      try {
        const result = await validateProjectBlocks(
          selectedProject.id,
          blocks.map((block, index) => ({ ...toBlockWrite(block), index })),
        );
        setValidation(result);
        setBlockMessage(result.ok ? "Блоки валидны." : "Есть ошибки в блоках.");
      } catch (caught) {
        setBlockMessage(caught instanceof Error ? caught.message : "Не удалось проверить блоки.");
      }
    });
  }

  function saveBlocks() {
    if (!selectedProject) {
      return;
    }

    startTransition(async () => {
      try {
        const nextBlocks = await saveProjectBlocks(
          selectedProject.id,
          blocks.map((block, index) => ({ ...toBlockWrite(block), index })),
        );
        setBlocks(nextBlocks);
        setValidation(null);
        setBlockMessage("Блоки сохранены.");
      } catch (caught) {
        setBlockMessage(caught instanceof Error ? caught.message : "Не удалось сохранить блоки.");
      }
    });
  }

  function addReviewBlock() {
    const lastEnd = blocks.reduce((max, block) => Math.max(max, block.end_ms), 0);
    const targetEnd = selectedProject?.duration_ms ?? lastEnd + 5000;
    setBlocks((current) => [...current, createReviewBlock(current.length, lastEnd, targetEnd)]);
  }

  function patchBlock(blockId: string, patch: Partial<MediaBlock>) {
    setBlocks((current) =>
      current.map((block, index) =>
        block.id === blockId ? { ...block, ...patch, index } : { ...block, index },
      ),
    );
    setValidation(null);
  }

  function removeBlock(blockId: string) {
    setBlocks((current) =>
      current.filter((block) => block.id !== blockId).map((block, index) => ({ ...block, index })),
    );
    setValidation(null);
  }

  function startDiarization() {
    if (!selectedProject) {
      return;
    }

    setError(null);
    setBlockMessage(null);
    startTransition(async () => {
      try {
        await diarizeProject(selectedProject.id);
        await refreshProjects();
        await refreshJobs(selectedProject.id);
        setBlockMessage("Запущено разделение по спикерам.");
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Не удалось запустить разделение по спикерам.");
      }
    });
  }

  function startTranslation() {
    if (!selectedProject) {
      return;
    }
    if (segments.length === 0) {
      setTranslationMessage("Сначала раздели проект по спикерам.");
      return;
    }
    if (!hasEsDubBlock) {
      setTranslationMessage("Для перевода нужен хотя бы один блок ES_DUB. Измени тип блока, сохрани и снова раздели по спикерам.");
      return;
    }
    setTranslationMessage(null);
    setError(null);
    startTransition(async () => {
      try {
        await translateProject(selectedProject.id);
        wasTranslateActive.current = true;
        await refreshJobs(selectedProject.id);
        setTranslationMessage("Запущен перевод испанских реплик. Одобренные реплики защищены.");
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Не удалось запустить перевод.");
      }
    });
  }

  function addGlossaryTerm() {
    if (!selectedProject) {
      return;
    }
    const now = new Date().toISOString();
    setGlossary((current) => [
      ...current,
      {
        id: `draft-${crypto.randomUUID()}`,
        project_id: selectedProject.id,
        source_term: "",
        target_term: "",
        created_at: now,
        updated_at: now,
      },
    ]);
  }

  function patchGlossaryTerm(termId: string, patch: Partial<GlossaryTerm>) {
    setGlossary((current) =>
      current.map((term) => (term.id === termId ? { ...term, ...patch } : term)),
    );
  }

  function removeGlossaryTerm(termId: string) {
    setGlossary((current) => current.filter((term) => term.id !== termId));
  }

  function saveGlossary() {
    if (!selectedProject) {
      return;
    }
    setGlossaryMessage(null);
    startTransition(async () => {
      try {
        const nextGlossary = await saveProjectGlossary(
          selectedProject.id,
          glossary
            .filter((term) => term.source_term.trim() && term.target_term.trim())
            .map((term) => ({
              id: term.id.startsWith("draft-") ? null : term.id,
              source_term: term.source_term.trim(),
              target_term: term.target_term.trim(),
            })),
        );
        setGlossary(nextGlossary);
        setGlossaryMessage("Глоссарий сохранён.");
      } catch (caught) {
        setGlossaryMessage(caught instanceof Error ? caught.message : "Не удалось сохранить глоссарий.");
      }
    });
  }

  function applyCompactTranslation(segment: Segment) {
    if (!segment.compact_translation) {
      return;
    }
    patchSegment(segment.id, {
      translated_text: segment.compact_translation,
      approved: false,
    });
  }

  function saveSpeakers() {
    if (!selectedProject) {
      return;
    }
    setSpeakerMessage(null);
    startTransition(async () => {
      try {
        const payload = speakers.map((s) => ({ id: s.id, display_name: s.display_name }));
        const nextSpeakers = await saveProjectSpeakers(selectedProject.id, payload);
        setSpeakers(nextSpeakers);
        setSpeakerMessage("Имена спикеров сохранены.");
      } catch (caught) {
        setSpeakerMessage(caught instanceof Error ? caught.message : "Не удалось сохранить имена.");
      }
    });
  }

  function patchSpeaker(speakerId: string, displayName: string) {
    setSpeakers((current) =>
      current.map((s) => (s.id === speakerId ? { ...s, display_name: displayName } : s)),
    );
  }

  function saveSegments() {
    if (!selectedProject) {
      return;
    }
    setSegmentMessage(null);
    startTransition(async () => {
      try {
        const payload = segments.map((seg) => ({
          id: seg.id,
          speaker_id: seg.speaker_id,
          skip_tts: seg.skip_tts,
          approved: seg.approved,
          audio_action: seg.audio_action,
          review_required: seg.review_required,
          source_text: seg.source_text,
          translated_text: seg.translated_text,
          compact_translation: seg.compact_translation,
          detected_language: seg.detected_language,
        }));
        const nextSegments = await saveProjectSegments(selectedProject.id, payload);
        setSegments(nextSegments);
        setSegmentMessage("Изменения в репликах сохранены.");
      } catch (caught) {
        setSegmentMessage(caught instanceof Error ? caught.message : "Не удалось сохранить реплики.");
      }
    });
  }

  function patchSegment(segmentId: string, patch: Partial<Segment>) {
    const invalidatesApproval =
      "source_text" in patch ||
      "translated_text" in patch ||
      "compact_translation" in patch ||
      "detected_language" in patch;
    setSegments((current) =>
      current.map((segment) =>
        segment.id === segmentId
          ? { ...segment, ...patch, ...(invalidatesApproval ? { approved: false } : {}) }
          : segment,
      ),
    );
  }

  return (
    <main className="px-5 py-6">
      <div className="mx-auto flex max-w-7xl flex-col gap-5">
        <section className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="text-sm text-[var(--muted)]">Локальный MVP · Phase 4</p>
            <h1 className="mt-1 text-3xl font-semibold tracking-normal">Панель проектов</h1>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button onClick={refreshPreflight} type="button" variant="secondary">
              <Activity aria-hidden="true" className="size-4" />
              Диагностика
            </Button>
            <Button form="create-project-form" type="submit">
              <Plus aria-hidden="true" className="size-4" />
              Новый проект
            </Button>
          </div>
        </section>

        {error ? (
          <div className="rounded-md border border-[color-mix(in_srgb,var(--danger)_35%,var(--border))] bg-[var(--surface)] p-3 text-sm text-[var(--danger)]">
            {error}
          </div>
        ) : null}

        <section className="grid gap-3 md:grid-cols-4">
          <div className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="text-sm font-medium text-[var(--muted)]">Backend</div>
              <Server aria-hidden="true" className="size-4 text-[var(--muted)]" />
            </div>
            <div className="mt-3">
              <StatusPill tone={initialHealth.ok ? "success" : "warning"}>
                {initialHealth.ok ? "Доступен" : "Недоступен"}
              </StatusPill>
            </div>
            <p className="mt-3 text-sm text-[var(--muted)]">{initialHealth.message}</p>
          </div>

          <div className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="text-sm font-medium text-[var(--muted)]">Окружение</div>
              <Activity aria-hidden="true" className="size-4 text-[var(--muted)]" />
            </div>
            <div className="mt-3">
              <StatusPill tone={mediaToolsReady ? "success" : "warning"}>
                {mediaToolsReady ? "Готово" : "Нужен FFmpeg"}
              </StatusPill>
            </div>
            <p className="mt-3 text-sm text-[var(--muted)]">{mediaToolsMessage}</p>
            {!mediaToolsReady ? (
              <div className="mt-3 flex flex-col gap-1 text-xs text-[var(--muted)]">
                <span>ffmpeg: {ffmpegCheck?.message ?? "не проверен"}</span>
                <span>ffprobe: {ffprobeCheck?.message ?? "не проверен"}</span>
              </div>
            ) : null}
          </div>

          <div className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="text-sm font-medium text-[var(--muted)]">Хранилище</div>
              <Database aria-hidden="true" className="size-4 text-[var(--muted)]" />
            </div>
            <div className="mt-3 text-2xl font-semibold">{projects.length}</div>
            <p className="mt-2 text-sm text-[var(--muted)]">Проектов в локальной SQLite базе.</p>
          </div>

          <div className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="text-sm font-medium text-[var(--muted)]">Language blocks</div>
              <Wand2 aria-hidden="true" className="size-4 text-[var(--muted)]" />
            </div>
            <div className="mt-3">
              <StatusPill tone={validationTone(validation)}>
                {validation ? (validation.ok ? "Валидны" : "Есть ошибки") : `${blocks.length} блоков`}
              </StatusPill>
            </div>
            <p className="mt-3 text-sm text-[var(--muted)]">
              RU сохраняется оригиналом, ES пойдёт в дубляж на следующих фазах.
            </p>
          </div>
        </section>

        <section className="grid gap-5 xl:grid-cols-[360px_1fr]">
          <div className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-4">
            <h2 className="text-base font-semibold">Новый проект</h2>
            <form className="mt-4 flex flex-col gap-3" id="create-project-form" onSubmit={submitProject}>
              <label className="text-sm">
                <span className="text-[var(--muted)]">Название</span>
                <input
                  className="mt-1 h-10 w-full rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-3 outline-none focus:border-[var(--accent)]"
                  onChange={(event) => setProjectName(event.target.value)}
                  placeholder="Интервью 0619"
                  required
                  value={projectName}
                />
              </label>
              <div className="grid grid-cols-2 gap-3">
                <label className="text-sm">
                  <span className="text-[var(--muted)]">Мин. спикеров</span>
                  <input
                    className="mt-1 h-10 w-full rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-3 outline-none focus:border-[var(--accent)]"
                    max={6}
                    min={1}
                    onChange={(event) => setSpeakerMin(Number(event.target.value))}
                    type="number"
                    value={speakerMin}
                  />
                </label>
                <label className="text-sm">
                  <span className="text-[var(--muted)]">Макс. спикеров</span>
                  <input
                    className="mt-1 h-10 w-full rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-3 outline-none focus:border-[var(--accent)]"
                    max={6}
                    min={1}
                    onChange={(event) => setSpeakerMax(Number(event.target.value))}
                    type="number"
                    value={speakerMax}
                  />
                </label>
              </div>
              <Button disabled={isPending} type="submit">
                <Plus aria-hidden="true" className="size-4" />
                Создать
              </Button>
            </form>
          </div>

          <div className="rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] p-4">
            <div className="mb-4 flex items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold">Pipeline</h2>
                <p className="mt-1 text-sm text-[var(--muted)]">
                  {selectedProject ? selectedProject.name : "Создай проект, чтобы начать."}
                </p>
              </div>
              <StatusPill tone={selectedProject ? getProjectTone(selectedProject.status) : "neutral"}>
                {selectedProject ? statusLabels[selectedProject.status] ?? selectedProject.status : "Нет проекта"}
              </StatusPill>
            </div>
            <PipelineSteps steps={buildPipeline(selectedProject?.status ?? "EMPTY", activeJob?.type)} />
            {highlightedJob ? (
              <div className="mt-3 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-sm">
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <div className="font-medium">
                      {isActiveJob(highlightedJob) ? "Текущая задача" : "Последняя ошибка"}:{" "}
                      {highlightedJob.type}
                    </div>
                    <div className="mt-1 text-xs text-[var(--muted)]">
                      {highlightedJob.stage_message ??
                        highlightedJob.error_message ??
                        "Ожидает обработки worker-ом."}
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <div className="h-2 w-28 rounded-full bg-[var(--surface-subtle)]">
                      <div
                        className="h-2 rounded-full bg-[var(--accent)]"
                        style={{ width: `${highlightedJob.progress}%` }}
                      />
                    </div>
                    <StatusPill
                      tone={
                        highlightedJob.status === "SUCCEEDED"
                          ? "success"
                          : highlightedJob.status === "FAILED"
                            ? "warning"
                            : "neutral"
                      }
                    >
                      {highlightedJob.status}
                    </StatusPill>
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        </section>

        <section className="rounded-md border border-[var(--border)] bg-[var(--surface)]">
          <div className="flex flex-col gap-3 border-b border-[var(--border)] px-4 py-3 md:flex-row md:items-center md:justify-between">
            <h2 className="text-base font-semibold">Проекты</h2>
            <div className="flex flex-wrap gap-2">
              <label
                aria-disabled={uploadDisabled}
                className={`inline-flex h-10 items-center justify-center gap-2 rounded-md border border-[var(--border)] bg-[var(--surface)] px-4 text-sm font-medium ${
                  uploadDisabled
                    ? "cursor-not-allowed opacity-55"
                    : "cursor-pointer hover:bg-[var(--surface-subtle)]"
                }`}
                title={mediaToolsReady ? "Загрузить видео" : mediaToolsMessage}
              >
                <FileVideo aria-hidden="true" className="size-4" />
                Загрузить видео
                <input
                  accept=".mp4,.mov,.mkv,.webm,video/mp4,video/quicktime,video/webm"
                  className="hidden"
                  disabled={uploadDisabled}
                  onChange={uploadFile}
                  type="file"
                />
              </label>
              <Button
                disabled={!selectedProject?.source_filename || isPending || !mediaToolsReady}
                onClick={startAnalysis}
                type="button"
                variant="secondary"
              >
                <Wand2 aria-hidden="true" className="size-4" />
                Расшифровать
              </Button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] border-collapse text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-xs uppercase text-[var(--muted)]">
                  <th className="px-4 py-3 font-medium">Название</th>
                  <th className="px-4 py-3 font-medium">Файл</th>
                  <th className="px-4 py-3 font-medium">Статус</th>
                  <th className="px-4 py-3 font-medium">Длительность</th>
                  <th className="px-4 py-3 font-medium">Размер</th>
                  <th className="px-4 py-3 font-medium">Обновлено</th>
                  <th className="px-4 py-3 font-medium"> </th>
                </tr>
              </thead>
              <tbody>
                {projects.length === 0 ? (
                  <tr>
                    <td className="px-4 py-8 text-center text-[var(--muted)]" colSpan={7}>
                      Проектов пока нет.
                    </td>
                  </tr>
                ) : (
                  projects.map((project) => (
                    <tr
                      className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--surface-subtle)]"
                      key={project.id}
                    >
                      <td className="px-4 py-3">
                        <button
                          className="font-medium text-[var(--foreground)] hover:text-[var(--accent)]"
                          onClick={() => setSelectedProjectId(project.id)}
                          type="button"
                        >
                          {project.name}
                        </button>
                      </td>
                      <td className="px-4 py-3 text-[var(--muted)]">{project.source_filename ?? "-"}</td>
                      <td className="px-4 py-3">
                        <StatusPill tone={getProjectTone(project.status)}>
                          {statusLabels[project.status] ?? project.status}
                        </StatusPill>
                      </td>
                      <td className="px-4 py-3 text-[var(--muted)]">
                        {formatDuration(project.duration_ms)}
                      </td>
                      <td className="px-4 py-3 text-[var(--muted)]">{formatBytes(project.file_size_bytes)}</td>
                      <td className="px-4 py-3 text-[var(--muted)]">{formatDate(project.updated_at)}</td>
                      <td className="px-4 py-3 text-right">
                        <Button
                          aria-label={`Удалить проект ${project.name}`}
                          onClick={() => removeProject(project.id)}
                          type="button"
                          variant="ghost"
                        >
                          <Trash2 aria-hidden="true" className="size-4" />
                        </Button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="rounded-md border border-[var(--border)] bg-[var(--surface)]">
          <div className="flex flex-col gap-3 border-b border-[var(--border)] px-4 py-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <h2 className="text-base font-semibold">Language blocks</h2>
              <p className="mt-1 text-sm text-[var(--muted)]">
                {selectedProject
                  ? `${selectedProject.name}: ${blocks.length} блоков`
                  : "Выбери проект для разметки."}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button disabled={suggestDisabled} onClick={suggestBlocks} title={suggestTitle} type="button">
                <Wand2 aria-hidden="true" className="size-4" />
                Предложить
              </Button>
              <Button disabled={!selectedProject || blocks.length === 0 || isPending} onClick={validateBlocks} type="button" variant="secondary">
                <CheckCircle2 aria-hidden="true" className="size-4" />
                Проверить
              </Button>
              <Button disabled={!selectedProject || blocks.length === 0 || isPending} onClick={saveBlocks} type="button" variant="secondary">
                <Save aria-hidden="true" className="size-4" />
                Сохранить
              </Button>
              <Button disabled={!selectedProject || blocks.length === 0 || isPending} onClick={startDiarization} type="button" variant="secondary">
                <Users aria-hidden="true" className="size-4" />
                Разделить по спикерам
              </Button>
              <Button disabled={!selectedProject || isPending} onClick={addReviewBlock} type="button" variant="ghost">
                <Plus aria-hidden="true" className="size-4" />
                Review
              </Button>
            </div>
          </div>

          {blockMessage ? <div className="border-b border-[var(--border)] px-4 py-3 text-sm text-[var(--muted)]">{blockMessage}</div> : null}

          {validation ? (
            <div className="border-b border-[var(--border)] px-4 py-3 text-sm">
              <StatusPill tone={validationTone(validation)}>
                {validation.ok ? "Ошибок нет" : `${validation.errors.length} ошибок`}
              </StatusPill>
              {[...validation.errors, ...validation.warnings].length > 0 ? (
                <div className="mt-2 flex flex-col gap-1 text-[var(--muted)]">
                  {[...validation.errors, ...validation.warnings].map((item) => (
                    <div key={`${item.code}-${item.index ?? "all"}`}>
                      {item.code}: {item.message}
                    </div>
                  ))}
                </div>
              ) : null}
            </div>
          ) : null}

          <div className="overflow-x-auto">
            <table className="w-full min-w-[980px] border-collapse text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-xs uppercase text-[var(--muted)]">
                  <th className="px-4 py-3 font-medium">#</th>
                  <th className="px-4 py-3 font-medium">Начало, мс</th>
                  <th className="px-4 py-3 font-medium">Конец, мс</th>
                  <th className="px-4 py-3 font-medium">Тип</th>
                  <th className="px-4 py-3 font-medium">Язык</th>
                  <th className="px-4 py-3 font-medium">Confidence</th>
                  <th className="px-4 py-3 font-medium">Review</th>
                  <th className="px-4 py-3 font-medium">Lock</th>
                  <th className="px-4 py-3 font-medium"> </th>
                </tr>
              </thead>
              <tbody>
                {blocks.length === 0 ? (
                  <tr>
                    <td className="px-4 py-8 text-center text-[var(--muted)]" colSpan={9}>
                      Блоков пока нет. После транскрипции нажми “Предложить”.
                    </td>
                  </tr>
                ) : (
                  blocks.map((block, index) => (
                    <tr className="border-b border-[var(--border)] last:border-0" key={block.id}>
                      <td className="px-4 py-3 text-[var(--muted)]">{index + 1}</td>
                      <td className="px-4 py-3">
                        <input
                          className="h-9 w-28 rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2 outline-none focus:border-[var(--accent)]"
                          min={0}
                          onChange={(event) => patchBlock(block.id, { start_ms: Number(event.target.value) })}
                          type="number"
                          value={block.start_ms}
                        />
                      </td>
                      <td className="px-4 py-3">
                        <input
                          className="h-9 w-28 rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2 outline-none focus:border-[var(--accent)]"
                          min={0}
                          onChange={(event) => patchBlock(block.id, { end_ms: Number(event.target.value) })}
                          type="number"
                          value={block.end_ms}
                        />
                      </td>
                      <td className="px-4 py-3">
                        <select
                          className="h-9 w-36 rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2 outline-none focus:border-[var(--accent)]"
                          onChange={(event) => {
                            const mode = event.target.value;
                            patchBlock(block.id, {
                              mode,
                              detected_language: languageForMode(mode),
                              review_required: mode === "REVIEW",
                            });
                          }}
                          value={block.mode}
                        >
                          {blockModes.map((mode) => (
                            <option key={mode} value={mode}>
                              {blockModeLabels[mode]}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-4 py-3 text-[var(--muted)]">{block.detected_language}</td>
                      <td className="px-4 py-3 text-[var(--muted)]">
                        {block.confidence === null ? "-" : block.confidence.toFixed(2)}
                      </td>
                      <td className="px-4 py-3">
                        <input
                          checked={block.review_required}
                          onChange={(event) => patchBlock(block.id, { review_required: event.target.checked })}
                          type="checkbox"
                        />
                      </td>
                      <td className="px-4 py-3">
                        <Button
                          aria-label={block.manually_locked ? "Разблокировать блок" : "Заблокировать блок"}
                          onClick={() => patchBlock(block.id, { manually_locked: !block.manually_locked })}
                          type="button"
                          variant="ghost"
                        >
                          {block.manually_locked ? (
                            <Lock aria-hidden="true" className="size-4" />
                          ) : (
                            <Unlock aria-hidden="true" className="size-4" />
                          )}
                        </Button>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <Button
                          aria-label="Удалить блок"
                          onClick={() => removeBlock(block.id)}
                          type="button"
                          variant="ghost"
                        >
                          <Trash2 aria-hidden="true" className="size-4" />
                        </Button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        {segments.length > 0 ? (
          <section className="rounded-md border border-[var(--border)] bg-[var(--surface)]">
            <div className="flex flex-col gap-3 border-b border-[var(--border)] px-4 py-3 lg:flex-row lg:items-center lg:justify-between">
              <div>
                <h2 className="text-base font-semibold">Спикеры, перевод и проверка</h2>
                <p className="mt-1 text-sm text-[var(--muted)]">
                  Переводятся только реплики ES_DUB. Fit ratio здесь только предварительный.
                </p>
                {translationMessage ? (
                  <p className="mt-1 text-xs text-[var(--muted)]">{translationMessage}</p>
                ) : null}
              </div>
              <Button disabled={translationDisabled} onClick={startTranslation} title={translationTitle} type="button">
                <Languages aria-hidden="true" className="size-4" />
                Перевести испанские реплики
              </Button>
            </div>

            <div className="grid gap-6 p-4 lg:grid-cols-[280px_1fr]">
              {/* Left Column: Speakers */}
              <div className="flex flex-col gap-4 border-r border-[var(--border)] pr-6">
                <div>
                  <h3 className="text-sm font-semibold text-[var(--foreground)] mb-2">Имена спикеров</h3>
                  {speakerMessage ? <div className="text-xs text-[var(--muted)] mb-2">{speakerMessage}</div> : null}
                  <div className="flex flex-col gap-2">
                    {speakers.map((spk) => (
                      <div key={spk.id} className="flex items-center gap-2">
                        <span className="text-xs font-mono text-[var(--muted)] w-20 truncate">{spk.label}:</span>
                        <input
                          className="h-8 flex-1 rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2 text-xs outline-none focus:border-[var(--accent)]"
                          onChange={(e) => patchSpeaker(spk.id, e.target.value)}
                          type="text"
                          value={spk.display_name}
                        />
                      </div>
                    ))}
                  </div>
                </div>
                <Button disabled={isPending} onClick={saveSpeakers} type="button" variant="secondary" className="w-full">
                  <Save aria-hidden="true" className="size-4 mr-2" />
                  Сохранить имена
                </Button>

                <div className="border-t border-[var(--border)] pt-4">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-[var(--foreground)]">Глоссарий проекта</h3>
                    <Button onClick={addGlossaryTerm} type="button" variant="ghost">
                      <Plus aria-hidden="true" className="size-4" />
                    </Button>
                  </div>
                  {glossaryMessage ? (
                    <div className="mb-2 text-xs text-[var(--muted)]">{glossaryMessage}</div>
                  ) : null}
                  <div className="flex max-h-64 flex-col gap-2 overflow-y-auto">
                    {glossary.length === 0 ? (
                      <p className="text-xs text-[var(--muted)]">Термины пока не добавлены.</p>
                    ) : (
                      glossary.map((term) => (
                        <div className="grid grid-cols-[1fr_1fr_auto] gap-1" key={term.id}>
                          <input
                            aria-label="Испанский термин"
                            className="h-8 min-w-0 rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2 text-xs outline-none focus:border-[var(--accent)]"
                            onChange={(event) =>
                              patchGlossaryTerm(term.id, { source_term: event.target.value })
                            }
                            placeholder="hormigón"
                            value={term.source_term}
                          />
                          <input
                            aria-label="Русский перевод термина"
                            className="h-8 min-w-0 rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2 text-xs outline-none focus:border-[var(--accent)]"
                            onChange={(event) =>
                              patchGlossaryTerm(term.id, { target_term: event.target.value })
                            }
                            placeholder="бетон"
                            value={term.target_term}
                          />
                          <Button
                            aria-label="Удалить термин"
                            onClick={() => removeGlossaryTerm(term.id)}
                            type="button"
                            variant="ghost"
                          >
                            <Trash2 aria-hidden="true" className="size-4" />
                          </Button>
                        </div>
                      ))
                    )}
                  </div>
                  <Button
                    className="mt-3 w-full"
                    disabled={isPending}
                    onClick={saveGlossary}
                    type="button"
                    variant="secondary"
                  >
                    <Save aria-hidden="true" className="size-4" />
                    Сохранить глоссарий
                  </Button>
                </div>
              </div>

              {/* Right Column: Segments */}
              <div className="flex flex-col gap-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-[var(--foreground)]">Список реплик</h3>
                  {segmentMessage ? <div className="text-xs text-[var(--muted)]">{segmentMessage}</div> : null}
                </div>
                <div className="overflow-x-auto max-h-[500px] overflow-y-auto border border-[var(--border)] rounded-md">
                  <table className="w-full border-collapse text-xs">
                    <thead>
                      <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left uppercase text-[var(--muted)]">
                        <th className="px-3 py-2 font-medium w-12">#</th>
                        <th className="px-3 py-2 font-medium w-32">Время</th>
                        <th className="px-3 py-2 font-medium w-36">Спикер</th>
                        <th className="min-w-56 px-3 py-2 font-medium">Исходный текст</th>
                        <th className="w-28 px-3 py-2 font-medium">Язык</th>
                        <th className="min-w-64 px-3 py-2 font-medium">Перевод</th>
                        <th className="min-w-56 px-3 py-2 font-medium">Compact candidate</th>
                        <th className="min-w-40 px-3 py-2 font-medium">Fit и флаги</th>
                        <th className="px-3 py-2 font-medium w-32">Коллизия</th>
                        <th className="px-3 py-2 font-medium w-24">Skip TTS</th>
                        <th className="px-3 py-2 font-medium w-24">OK</th>
                      </tr>
                    </thead>
                    <tbody>
                      {segments.map((seg, index) => (
                        <tr key={seg.id} className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--surface-subtle)]">
                          <td className="px-3 py-2 text-[var(--muted)]">{index + 1}</td>
                          <td className="px-3 py-2 font-mono text-[var(--muted)]">
                            {formatDuration(seg.start_ms)} - {formatDuration(seg.end_ms)}
                          </td>
                          <td className="px-3 py-2">
                            {seg.detected_language === "ru" ? (
                              <span className="text-[var(--muted)] font-mono text-xs">RU (Original)</span>
                            ) : (
                              <select
                                className="h-8 w-full rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2 outline-none focus:border-[var(--accent)]"
                                onChange={(e) => patchSegment(seg.id, { speaker_id: e.target.value })}
                                value={seg.speaker_id || ""}
                              >
                                <option value="">- Не задан -</option>
                                {speakers.map((s) => (
                                  <option key={s.id} value={s.id}>
                                    {s.display_name}
                                  </option>
                                ))}
                              </select>
                            )}
                          </td>
                          <td className="px-3 py-2">
                            <textarea
                              className="min-h-16 w-full rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-1 outline-none focus:border-[var(--accent)]"
                              onChange={(e) => patchSegment(seg.id, { source_text: e.target.value })}
                              value={seg.source_text}
                            />
                          </td>
                          <td className="px-3 py-2">
                            <select
                              className="h-8 w-full rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2 outline-none focus:border-[var(--accent)]"
                              onChange={(e) => patchSegment(seg.id, { detected_language: e.target.value })}
                              value={seg.detected_language}
                            >
                              <option value="ru">ru</option>
                              <option value="es">es</option>
                              <option value="mixed">mixed</option>
                              <option value="unknown">unknown</option>
                            </select>
                            <div className="mt-1 text-[10px] text-[var(--muted)]">
                              {seg.language_confidence === null
                                ? "уверенность —"
                                : `уверенность ${seg.language_confidence.toFixed(2)}`}
                            </div>
                          </td>
                          <td className="px-3 py-2">
                            {seg.detected_language === "ru" && seg.translated_text === null ? (
                              <span className="text-[var(--muted)]">Оригинал сохраняется</span>
                            ) : (
                              <textarea
                                className="min-h-16 w-full rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-1 outline-none focus:border-[var(--accent)]"
                                onChange={(e) =>
                                  patchSegment(seg.id, { translated_text: e.target.value })
                                }
                                placeholder="Русский перевод"
                                value={seg.translated_text ?? ""}
                              />
                            )}
                          </td>
                          <td className="px-3 py-2">
                            {seg.compact_translation ? (
                              <div className="flex flex-col gap-2">
                                <p>{seg.compact_translation}</p>
                                <Button
                                  onClick={() => applyCompactTranslation(seg)}
                                  type="button"
                                  variant="secondary"
                                >
                                  Использовать
                                </Button>
                              </div>
                            ) : (
                              <span className="text-[var(--muted)]">—</span>
                            )}
                          </td>
                          <td className="px-3 py-2 align-top">
                            {seg.estimated_fit_ratio === null ? (
                              <span className="text-[var(--muted)]">Оценка —</span>
                            ) : (
                              <span
                                className={`inline-block rounded px-2 py-0.5 text-[10px] font-medium ${
                                  estimatedFitState(seg.estimated_fit_ratio) === "review"
                                    ? "bg-red-100 text-red-800"
                                    : estimatedFitState(seg.estimated_fit_ratio) === "warning"
                                      ? "bg-yellow-100 text-yellow-800"
                                      : "bg-green-100 text-green-800"
                                }`}
                              >
                                estimated {seg.estimated_fit_ratio.toFixed(2)}
                              </span>
                            )}
                            <div className="mt-2 flex flex-wrap gap-1">
                              {seg.review_flags.map((flag) => (
                                <span
                                  className="rounded bg-[var(--surface-subtle)] px-1.5 py-0.5 text-[9px] text-[var(--muted)]"
                                  key={flag}
                                >
                                  {flag}
                                </span>
                              ))}
                            </div>
                          </td>
                          <td className="px-3 py-2">
                            {seg.overlap_type === "CONTENT_OVERLAP" ? (
                              <span className="inline-block px-2 py-0.5 rounded bg-red-100 text-red-800 text-[10px] font-medium">
                                Коллизия (overlap)
                              </span>
                            ) : seg.overlap_type === "SHORT_BACKCHANNEL" ? (
                              <span className="inline-block px-2 py-0.5 rounded bg-yellow-100 text-yellow-800 text-[10px] font-medium">
                                Backchannel
                              </span>
                            ) : (
                              <span className="text-[var(--muted)]">-</span>
                            )}
                          </td>
                          <td className="px-3 py-2 text-center">
                            <input
                              checked={seg.skip_tts}
                              onChange={(e) => patchSegment(seg.id, { skip_tts: e.target.checked })}
                              type="checkbox"
                            />
                          </td>
                          <td className="px-3 py-2 text-center">
                            <input
                              checked={seg.approved}
                              disabled={!canApproveSegment(seg)}
                              onChange={(e) => patchSegment(seg.id, { approved: e.target.checked })}
                              title={
                                seg.review_required
                                  ? "Реплика требует явной ручной проверки"
                                  : "Одобрить реплику"
                              }
                              type="checkbox"
                            />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="flex justify-end">
                  <Button disabled={isPending} onClick={saveSegments} type="button">
                    <Save aria-hidden="true" className="size-4 mr-2" />
                    Сохранить реплики
                  </Button>
                </div>
              </div>
            </div>
          </section>
        ) : null}

        <section className="rounded-md border border-[var(--border)] bg-[var(--surface)]">
          <div className="border-b border-[var(--border)] px-4 py-3">
            <h2 className="text-base font-semibold">Jobs</h2>
          </div>
          <div className="divide-y divide-[var(--border)]">
            {visibleJobs.length === 0 ? (
              <div className="px-4 py-6 text-sm text-[var(--muted)]">Задач пока нет.</div>
            ) : (
              visibleJobs.map((job) => (
                <div className="grid gap-2 px-4 py-3 text-sm md:grid-cols-[160px_1fr_120px]" key={job.id}>
                  <div className="font-medium">{job.type}</div>
                  <div>
                    <div className="h-2 rounded-full bg-[var(--surface-subtle)]">
                      <div
                        className="h-2 rounded-full bg-[var(--accent)]"
                        style={{ width: `${job.progress}%` }}
                      />
                    </div>
                    <div className="mt-2 text-xs text-[var(--muted)]">
                      {job.stage_message ?? job.error_message ?? "Ожидает запуска"}
                    </div>
                  </div>
                  <StatusPill
                    tone={job.status === "SUCCEEDED" ? "success" : job.status === "FAILED" ? "warning" : "neutral"}
                  >
                    {job.status}
                  </StatusPill>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </main>
  );
}
