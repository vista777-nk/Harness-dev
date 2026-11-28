import type {
  Credential,
  CredentialSaveInput,
  Event,
  Health,
  Run,
  RunCreateInput,
  RunStatus,
} from "./types";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(path, {
      credentials: "same-origin",
      ...init,
      headers,
    });
  } catch {
    throw new ApiError(0, "无法连接本机后台");
  }

  if (!response.ok) {
    let detail = await response.text();
    try {
      const parsed = JSON.parse(detail) as { detail?: unknown };
      if (typeof parsed.detail === "string") detail = parsed.detail;
    } catch {
      // Keep the raw body when it is not JSON.
    }
    throw new ApiError(response.status, detail || response.statusText);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  const contentType = response.headers.get("content-type") ?? "";
  return (
    contentType.includes("application/json")
      ? await response.json()
      : await response.text()
  ) as T;
}

export const api = {
  health: () => request<Health>("/api/health"),

  listRuns: () => request<Run[]>("/api/runs"),

  createRun: (input: RunCreateInput) =>
    request<Run>("/api/runs", {
      method: "POST",
      body: JSON.stringify({
        ...input,
        metadata: { ui: "react" },
      }),
    }),

  getRun: (runId: string) =>
    request<Run>(`/api/runs/${encodeURIComponent(runId)}`),

  listEvents: (runId: string) =>
    request<Event[]>(`/api/runs/${encodeURIComponent(runId)}/events`),

  appendEvent: (runId: string, type: string, payload: Record<string, unknown>) =>
    request<Event>(`/api/runs/${encodeURIComponent(runId)}/events`, {
      method: "POST",
      body: JSON.stringify({ type, payload }),
    }),

  updateRunStatus: (runId: string, status: RunStatus) =>
    request<Run>(`/api/runs/${encodeURIComponent(runId)}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),

  listCredentials: () => request<Credential[]>("/api/credentials"),

  saveCredential: (input: CredentialSaveInput) =>
    request<Credential>(
      `/api/credentials/${encodeURIComponent(input.provider)}/${encodeURIComponent(input.profile)}`,
      {
        method: "PUT",
        body: JSON.stringify({
          key: input.key,
          display_name: input.display_name,
        }),
      },
    ),

  deleteCredential: (provider: string, profile: string) =>
    request<void>(
      `/api/credentials/${encodeURIComponent(provider)}/${encodeURIComponent(profile)}`,
      { method: "DELETE" },
    ),
};

export function streamUrl(runId: string, after: number): string {
  return `/api/runs/${encodeURIComponent(runId)}/stream?after=${Math.max(after, 0)}`;
}
