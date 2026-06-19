export type ApiHealth = {
  ok: boolean;
  message: string;
};

export type Project = {
  id: string;
  name: string;
  status: string;
  source_filename: string | null;
  duration_ms: number | null;
  file_size_bytes: number | null;
  expected_speakers_min: number;
  expected_speakers_max: number;
  ducking_level: number;
  created_at: string;
  updated_at: string;
  last_error: string | null;
};

export type Job = {
  id: string;
  project_id: string;
  type: string;
  status: string;
  progress: number;
  stage_message: string | null;
  attempt: number;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
};

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    cache: "no-store",
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...init?.headers,
    },
  });

  if (!response.ok) {
    let message = `HTTP ${response.status}`;
    try {
      const body = (await response.json()) as { error?: { message?: string } };
      message = body.error?.message ?? message;
    } catch {
      // Keep the generic HTTP message.
    }
    throw new Error(message);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export async function getApiHealth(): Promise<ApiHealth> {
  try {
    const response = await fetch(`${API_BASE_URL}/health`, {
      cache: "no-store",
    });

    if (!response.ok) {
      return { ok: false, message: `HTTP ${response.status}` };
    }

    const body = (await response.json()) as { status?: string };
    return {
      ok: body.status === "ok",
      message: body.status === "ok" ? "API отвечает." : "API вернул неожиданный статус.",
    };
  } catch {
    return { ok: false, message: "API пока не запущен." };
  }
}

export async function listProjects(): Promise<Project[]> {
  return requestJson<Project[]>("/projects");
}

export async function createProject(input: {
  name: string;
  expected_speakers_min: number;
  expected_speakers_max: number;
}): Promise<Project> {
  return requestJson<Project>("/projects", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function deleteProject(projectId: string): Promise<void> {
  await requestJson<void>(`/projects/${projectId}`, { method: "DELETE" });
}

export async function uploadProjectSource(
  projectId: string,
  file: File,
): Promise<{ project: Project; job_id: string }> {
  const body = new FormData();
  body.append("file", file);
  return requestJson<{ project: Project; job_id: string }>(`/projects/${projectId}/upload`, {
    method: "POST",
    body,
  });
}

export async function listProjectJobs(projectId: string): Promise<Job[]> {
  return requestJson<Job[]>(`/projects/${projectId}/jobs`);
}

export async function retryJob(jobId: string): Promise<Job> {
  return requestJson<Job>(`/jobs/${jobId}/retry`, { method: "POST" });
}

export async function cancelJob(jobId: string): Promise<Job> {
  return requestJson<Job>(`/jobs/${jobId}/cancel`, { method: "POST" });
}
