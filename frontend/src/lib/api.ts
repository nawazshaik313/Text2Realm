// Every call to the backend goes through api(): cookies included, one silent token refresh on 401,
// and one error shape ({status, message, field}) for the forms.

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public field?: string,
  ) {
    super(message);
  }
}

const FALLBACK: Record<number, string> = {
  401: "Please sign in.",
  403: "You are not allowed to do that.",
  404: "Not found.",
  413: "That file is too large.",
  429: "Too many requests. Wait a little and try again.",
};

function parseDetail(detail: unknown, status: number): { message: string; field?: string } {
  if (typeof detail === "string") return { message: detail };
  if (detail && typeof detail === "object" && !Array.isArray(detail) && "message" in detail) {
    const d = detail as { message: string; field?: string };
    return { message: d.message, field: d.field };
  }
  if (Array.isArray(detail) && detail.length) {
    // FastAPI / pydantic validation errors: [{loc: ["body", "email"], msg: "..."}]
    const first = detail[0] as { loc?: (string | number)[]; msg?: string };
    const field = first.loc?.filter((x) => x !== "body").at(-1);
    return {
      message: (first.msg ?? "Check the form").replace(/^Value error, /, ""),
      field: field ? String(field) : undefined,
    };
  }
  return { message: FALLBACK[status] ?? (status >= 500 ? "Something went wrong on the server." : "Request failed.") };
}

let refreshing: Promise<boolean> | null = null;

/** One refresh at a time: ten parallel 401s share a single /auth/refresh. */
export function refreshSession(): Promise<boolean> {
  refreshing ??= fetch(`${API_URL}/auth/refresh`, { method: "POST", credentials: "include" })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => setTimeout(() => (refreshing = null), 0));
  return refreshing;
}

const NO_REFRESH = ["/auth/login", "/auth/signup", "/auth/refresh", "/auth/reset", "/auth/forgot"];

type Init = Omit<RequestInit, "body"> & { json?: unknown; body?: BodyInit };

export async function api<T = unknown>(path: string, init: Init = {}, retry = true): Promise<T> {
  const { json, headers, ...rest } = init;
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      credentials: "include",
      ...rest,
      headers: json !== undefined ? { "Content-Type": "application/json", ...headers } : headers,
      body: json !== undefined ? JSON.stringify(json) : rest.body,
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the backend running (make dev)?");
  }
  if (res.status === 401 && retry && !NO_REFRESH.includes(path) && (await refreshSession())) {
    return api<T>(path, init, false);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const { message, field } = parseDetail(body?.detail, res.status);
    throw new ApiError(res.status, message, field);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

/** Absolute URL for a backend file path such as video.files.video. */
export const fileUrl = (path?: string | null) => (path ? `${API_URL}${path}` : null);
export const downloadUrl = (path?: string | null) => (path ? `${API_URL}${path}?download=true` : null);
