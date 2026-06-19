"use client";

import { Activity, Database, FileVideo, Plus, Server, Trash2, Wand2 } from "lucide-react";
import { useEffect, useMemo, useState, useTransition } from "react";

import { PipelineSteps } from "@/components/pipeline-steps";
import { StatusPill } from "@/components/status-pill";
import { Button } from "@/components/ui/button";
import {
  createProject,
  deleteProject,
  type ApiHealth,
  type Job,
  listProjectJobs,
  listProjects,
  type Project,
  uploadProjectSource,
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

const pipelineLabels = ["Загрузка", "Аудио", "Расшифровка", "Спикеры", "Перевод", "Озвучка", "Сборка"];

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
    return "—";
  }

  const totalSeconds = Math.round(durationMs / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

function formatBytes(bytes: number | null) {
  if (bytes === null) {
    return "—";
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
  if (status === "UPLOADED" || status === "COMPLETED") {
    return "success" as const;
  }
  return "neutral" as const;
}

function buildPipeline(status: string) {
  const activeIndex = status === "EMPTY" ? 0 : status === "UPLOADED" ? 1 : status === "FAILED" ? 0 : 1;
  return pipelineLabels.map((label, index) => ({
    label,
    status: index < activeIndex ? ("done" as const) : index === activeIndex ? ("active" as const) : ("pending" as const),
  }));
}

export function ProjectDashboard({ initialHealth }: { initialHealth: ApiHealth }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [projectName, setProjectName] = useState("");
  const [speakerMin, setSpeakerMin] = useState(1);
  const [speakerMax, setSpeakerMax] = useState(6);
  const [error, setError] = useState<string | null>(null);
  const [isPending, startTransition] = useTransition();

  const selectedProject = useMemo(
    () => projects.find((project) => project.id === selectedProjectId) ?? projects[0] ?? null,
    [projects, selectedProjectId],
  );
  const visibleJobs = selectedProject ? jobs : [];

  async function refreshProjects() {
    const nextProjects = await listProjects();
    setProjects(nextProjects);
    setSelectedProjectId((current) => current ?? nextProjects[0]?.id ?? null);
  }

  async function refreshJobs(projectId: string) {
    setJobs(await listProjectJobs(projectId));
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
    }, 0);
    const timer = window.setInterval(() => {
      refreshJobs(selectedProject.id).catch(() => undefined);
      refreshProjects().catch(() => undefined);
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

  return (
    <main className="px-5 py-6">
      <div className="mx-auto flex max-w-7xl flex-col gap-5">
        <section className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="text-sm text-[var(--muted)]">Локальный MVP · Phase 1</p>
            <h1 className="mt-1 text-3xl font-semibold tracking-normal">Панель проектов</h1>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary">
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

        <section className="grid gap-3 md:grid-cols-3">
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
              <div className="text-sm font-medium text-[var(--muted)]">Хранилище</div>
              <Database aria-hidden="true" className="size-4 text-[var(--muted)]" />
            </div>
            <div className="mt-3 text-2xl font-semibold">{projects.length}</div>
            <p className="mt-2 text-sm text-[var(--muted)]">Проектов в локальной SQLite базе.</p>
          </div>

          <div className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="text-sm font-medium text-[var(--muted)]">TTS provider</div>
              <Wand2 aria-hidden="true" className="size-4 text-[var(--muted)]" />
            </div>
            <div className="mt-3">
              <StatusPill>mock</StatusPill>
            </div>
            <p className="mt-3 text-sm text-[var(--muted)]">ElevenLabs и VoxCPM2 подключаются adapter-ами.</p>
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
            <PipelineSteps steps={buildPipeline(selectedProject?.status ?? "EMPTY")} />
          </div>
        </section>

        <section className="rounded-md border border-[var(--border)] bg-[var(--surface)]">
          <div className="flex flex-col gap-3 border-b border-[var(--border)] px-4 py-3 md:flex-row md:items-center md:justify-between">
            <h2 className="text-base font-semibold">Проекты</h2>
            <label className="inline-flex h-10 cursor-pointer items-center justify-center gap-2 rounded-md border border-[var(--border)] bg-[var(--surface)] px-4 text-sm font-medium hover:bg-[var(--surface-subtle)]">
              <FileVideo aria-hidden="true" className="size-4" />
              Загрузить видео
              <input
                accept=".mp4,.mov,.mkv,.webm,video/mp4,video/quicktime,video/webm"
                className="hidden"
                disabled={!selectedProject || isPending}
                onChange={uploadFile}
                type="file"
              />
            </label>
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
                      <td className="px-4 py-3 text-[var(--muted)]">{project.source_filename ?? "—"}</td>
                      <td className="px-4 py-3">
                        <StatusPill tone={getProjectTone(project.status)}>
                          {statusLabels[project.status] ?? project.status}
                        </StatusPill>
                      </td>
                      <td className="px-4 py-3 text-[var(--muted)]">{formatDuration(project.duration_ms)}</td>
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
                  <StatusPill tone={job.status === "SUCCEEDED" ? "success" : job.status === "FAILED" ? "warning" : "neutral"}>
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
