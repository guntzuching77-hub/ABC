export class ApiError extends Error {
  constructor(public status: number, public code: string) { super(code); }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  // Unggah file: browser yang mengisi Content-Type-nya sendiri.
  try {
    res = await fetch(`/api${path}`, { credentials: "same-origin", cache: "no-store", ...init });
  } catch {
    throw new ApiError(0, "network");
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, typeof body?.detail === "string" ? body.detail : "server");
  return body as T;
}

export const get = <T,>(path: string) => call<T>(path);

export async function remove(path: string) {
  const { csrf_token } = await get<{ csrf_token: string }>("/auth/csrf");
  await call<void>(path, { method: "DELETE", headers: { "X-CSRF-Token": csrf_token } });
}

export async function upload<T>(path: string, file: Blob, fields: Record<string, string> = {}): Promise<T> {
  const { csrf_token } = await get<{ csrf_token: string }>("/auth/csrf");
  const body = new FormData();
  for (const [name, value] of Object.entries(fields)) body.append(name, value);
  body.append("file", file, file instanceof File ? file.name : "rekaman");
  return call<T>(path, { method: "POST", headers: { "X-CSRF-Token": csrf_token }, body });
}

export const post = <T = { ok: boolean },>(path: string, data?: unknown) => send<T>("POST", path, data);
export const patch = <T = { ok: boolean },>(path: string, data?: unknown) => send<T>("PATCH", path, data);

export const put = <T = { ok: boolean },>(path: string, data?: unknown) => send<T>("PUT", path, data);

async function send<T>(method: string, path: string, data?: unknown): Promise<T> {
  const { csrf_token } = await get<{ csrf_token: string }>("/auth/csrf");
  return call<T>(path, {
    method,
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf_token },
    body: data === undefined ? undefined : JSON.stringify(data),
  });
}
