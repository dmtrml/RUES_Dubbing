export type ApiHealth = {
  ok: boolean;
  message: string;
};

export type PreflightCheck = {
  name: string;
  ok: boolean;
  message: string;
};

export type ApiPreflight = {
  status: string;
  checks: PreflightCheck[];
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

export type MediaBlock = {
  id: string;
  project_id: string;
  index: number;
  start_ms: number;
  end_ms: number;
  mode: string;
  detected_language: string;
  confidence: number | null;
  manually_locked: boolean;
  review_required: boolean;
  created_at: string;
  updated_at: string;
};

export type Speaker = {
  id: string;
  project_id: string;
  label: string;
  display_name: string;
  sort_order: number;
};

export type SegmentWord = {
  start_ms: number;
  end_ms: number;
  text: string;
  speaker_label: string | null;
  probability: number | null;
};

export type GlossaryTerm = {
  id: string;
  project_id: string;
  source_term: string;
  target_term: string;
  created_at: string;
  updated_at: string;
};

export type Segment = {
  id: string;
  project_id: string;
  block_id: string | null;
  index: number;
  start_ms: number;
  end_ms: number;
  speaker_id: string | null;
  speaker_confidence: number | null;
  detected_language: string;
  language_confidence: number | null;
  source_text: string;
  translated_text: string | null;
  compact_translation: string | null;
  estimated_fit_ratio: number | null;
  review_flags: string[];
  translation_provider: string | null;
  translation_model: string | null;
  skip_tts: boolean;
  approved: boolean;
  voice_profile_id: string | null;
  active_tts_asset_id: string | null;
  overlap_type: string;
  overlap_group_id: string | null;
  audio_action: string;
  review_required: boolean;
  words: SegmentWord[] | null;
};


export type MediaBlockWrite = {
  id?: string | null;
  index: number;
  start_ms: number;
  end_ms: number;
  mode: string;
  detected_language: string;
  confidence: number | null;
  manually_locked: boolean;
  review_required: boolean;
};

export type BlockValidationMessage = {
  code: string;
  message: string;
  index: number | null;
};

export type BlockValidationResult = {
  ok: boolean;
  errors: BlockValidationMessage[];
  warnings: BlockValidationMessage[];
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

export async function getApiPreflight(): Promise<ApiPreflight> {
  try {
    return await requestJson<ApiPreflight>("/preflight");
  } catch {
    return {
      status: "warning",
      checks: [
        {
          name: "backend",
          ok: false,
          message: "API пока не запущен.",
        },
      ],
    };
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

export async function analyzeProject(projectId: string): Promise<Job> {
  return requestJson<Job>(`/projects/${projectId}/analyze`, { method: "POST" });
}

export async function listProjectJobs(projectId: string): Promise<Job[]> {
  return requestJson<Job[]>(`/projects/${projectId}/jobs`);
}

export async function listProjectBlocks(projectId: string): Promise<MediaBlock[]> {
  const response = await requestJson<{ blocks: MediaBlock[] }>(`/projects/${projectId}/blocks`);
  return response.blocks;
}

export async function suggestProjectBlocks(projectId: string): Promise<MediaBlock[]> {
  const response = await requestJson<{ blocks: MediaBlock[] }>(
    `/projects/${projectId}/blocks/suggest`,
    { method: "POST" },
  );
  return response.blocks;
}

export async function saveProjectBlocks(
  projectId: string,
  blocks: MediaBlockWrite[],
): Promise<MediaBlock[]> {
  const response = await requestJson<{ blocks: MediaBlock[] }>(`/projects/${projectId}/blocks`, {
    method: "PUT",
    body: JSON.stringify({ blocks }),
  });
  return response.blocks;
}

export async function validateProjectBlocks(
  projectId: string,
  blocks: MediaBlockWrite[],
): Promise<BlockValidationResult> {
  return requestJson<BlockValidationResult>(`/projects/${projectId}/blocks/validate`, {
    method: "POST",
    body: JSON.stringify({ blocks }),
  });
}

export async function retryJob(jobId: string): Promise<Job> {
  return requestJson<Job>(`/jobs/${jobId}/retry`, { method: "POST" });
}

export async function cancelJob(jobId: string): Promise<Job> {
  return requestJson<Job>(`/jobs/${jobId}/cancel`, { method: "POST" });
}

export async function translateProject(projectId: string): Promise<Job> {
  return requestJson<Job>(`/projects/${projectId}/translate`, { method: "POST" });
}

export async function listProjectGlossary(projectId: string): Promise<GlossaryTerm[]> {
  const response = await requestJson<{ terms: GlossaryTerm[] }>(
    `/projects/${projectId}/glossary`,
  );
  return response.terms;
}

export async function saveProjectGlossary(
  projectId: string,
  terms: { id?: string | null; source_term: string; target_term: string }[],
): Promise<GlossaryTerm[]> {
  const response = await requestJson<{ terms: GlossaryTerm[] }>(
    `/projects/${projectId}/glossary`,
    {
      method: "PUT",
      body: JSON.stringify({ terms }),
    },
  );
  return response.terms;
}

export async function diarizeProject(projectId: string): Promise<Job> {
  return requestJson<Job>(`/projects/${projectId}/diarize`, { method: "POST" });
}

export async function listProjectSpeakers(projectId: string): Promise<Speaker[]> {
  return requestJson<Speaker[]>(`/projects/${projectId}/speakers`);
}

export async function saveProjectSpeakers(
  projectId: string,
  speakers: { id: string; display_name: string }[],
): Promise<Speaker[]> {
  return requestJson<Speaker[]>(`/projects/${projectId}/speakers`, {
    method: "PUT",
    body: JSON.stringify(speakers),
  });
}

export async function listProjectSegments(projectId: string): Promise<Segment[]> {
  return requestJson<Segment[]>(`/projects/${projectId}/segments`);
}

export async function saveProjectSegments(
  projectId: string,
  segments: Partial<Segment>[],
): Promise<Segment[]> {
  return requestJson<Segment[]>(`/projects/${projectId}/segments`, {
    method: "PUT",
    body: JSON.stringify(segments),
  });
}
