import type { SourceError } from "./types";

let token: string | null = localStorage.getItem("synver_token");

export function setToken(t: string | null) {
  token = t;
  if (t) localStorage.setItem("synver_token", t);
  else localStorage.removeItem("synver_token");
}
export const hasToken = () => token !== null;

export class ApiError extends Error {
  status: number;
  code: string;
  details: SourceError[];
  constructor(status: number, code: string, message: string, details: SourceError[] = []) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export async function api<T = any>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  if (res.status === 204) return undefined as T;
  let data: any = null;
  try {
    data = await res.json();
  } catch {
    /* пустой ответ */
  }
  if (!res.ok) {
    if (res.status === 401) setToken(null);
    // ошибки проверки Pydantic приходят списком в поле detail
    const msg = data?.message ?? (Array.isArray(data?.detail) ? "Проверьте введённые данные" : "Ошибка запроса");
    throw new ApiError(res.status, data?.code ?? "error", msg, data?.details ?? []);
  }
  return data as T;
}
