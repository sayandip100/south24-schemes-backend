import type { Envelope, Page, Row } from "./types";

let csrfToken = "";
export function clearCSRF() {
  csrfToken = "";
}
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public details: Row | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}
export function apiPath(path: string): string {
  // Pagination links may contain the backend host; always keep browser requests same-origin.
  const parsed = new URL(path, "http://frontend.invalid");
  if (!parsed.pathname.startsWith("/api/")) throw new Error("Invalid API path");
  return parsed.pathname + parsed.search;
}
export function queryString(values: Row = {}) {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => {
    if (value !== "" && value !== undefined && value !== null)
      params.set(key, String(value));
  });
  const text = params.toString();
  return text ? "?" + text : "";
}
async function parse<T>(response: Response): Promise<Envelope<T>> {
  let body: Envelope<T>;
  try {
    body = await response.json();
  } catch {
    throw new ApiError(
      response.status || 502,
      "The API did not return JSON. Check that Django and its proxy are running.",
    );
  }
  if (!response.ok) {
    const details = body.data as Row | null;
    if (response.status === 403 && /csrf/i.test(body.message)) clearCSRF();
    if (response.status === 403 && details?.code === "password_change_required")
      window.dispatchEvent(new Event("auth:password-required"));
    if (
      response.status === 403 &&
      /authentication credentials|session.*expired/i.test(body.message)
    )
      window.dispatchEvent(new Event("auth:expired"));
    throw new ApiError(
      response.status,
      body.message || "Request failed",
      details,
    );
  }
  if (body.data && typeof body.data === "object" && "csrfToken" in body.data)
    csrfToken = String(body.data.csrfToken);
  return body;
}
export async function api<T = Row>(
  path: string,
  options: { method?: string; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  const method = options.method || "GET";
  const headers: Record<string, string> = { Accept: "application/json" };
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    if (!csrfToken) await api("/api/auth/csrf/");
    headers["X-CSRFToken"] = csrfToken;
  }
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(apiPath(path), {
      method,
      credentials: "include",
      headers,
      body:
        options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
      cache: "no-store",
    });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new ApiError(
      0,
      "Cannot reach the backend. Start Django on port 9000 and try again.",
    );
  }
  return (await parse<T>(response)).data;
}
export async function allRows<T = Row>(
  path: string,
  signal?: AbortSignal,
): Promise<T[]> {
  const output: T[] = [];
  let next: string | null = path;
  const seen = new Set<string>();
  while (next) {
    const url = apiPath(next);
    if (seen.has(url) || seen.size >= 500)
      throw new Error(
        "Could not finish loading the option list. Narrow your filters.",
      );
    seen.add(url);
    const data: Page<T> | T[] = await api(url, { signal });
    if (Array.isArray(data)) return [...output, ...data];
    output.push(...data.results);
    next = data.next;
  }
  return output;
}
export function errorText(error: unknown) {
  if (!(error instanceof Error)) return "An unexpected error occurred.";
  if (!(error instanceof ApiError) || !error.details?.errors)
    return error.message;
  function flatten(value: unknown, prefix = ""): string[] {
    if (Array.isArray(value))
      return value.flatMap((item) => flatten(item, prefix));
    if (value && typeof value === "object")
      return Object.entries(value).flatMap(([key, item]) =>
        flatten(item, prefix ? `${prefix} / ${key}` : key),
      );
    return [`${prefix ? prefix + ": " : ""}${String(value)}`];
  }
  return [error.message, ...flatten(error.details.errors)].join("\n");
}
export async function downloadReport(path: string) {
  const response = await fetch(apiPath(path), {
    credentials: "include",
    headers: { Accept: "*/*" },
    cache: "no-store",
  });
  if (!response.ok) {
    await parse(response);
    return;
  }
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") || "";
  const utf = disposition.match(/filename\*=UTF-8''([^;]+)/i);
  const plain = disposition.match(/filename="?([^";]+)"?/i);
  const requestedType = new URLSearchParams(path.split("?")[1]).get("file_type");
  const extension = requestedType === "pdf" || requestedType === "csv" ? requestedType : "xlsx";
  let filename = utf
    ? decodeURIComponent(utf[1])
    : plain?.[1] || `monitoring-report.${extension}`;
  filename = filename.replace(/[\\/]/g, "_");
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
