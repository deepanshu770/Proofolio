export interface ApiFieldError {
  field: string;
  message: string;
  type: string;
}

export interface ApiErrorOptions {
  status: number;
  code?: string;
  requestId?: string;
  retryAfterSeconds?: number;
  fieldErrors?: ApiFieldError[];
  cause?: unknown;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;
  readonly retryAfterSeconds?: number;
  readonly fieldErrors?: ApiFieldError[];

  constructor(message: string, options: ApiErrorOptions) {
    super(message, { cause: options.cause });
    this.name = "ApiClientError";
    this.status = options.status;
    this.code = options.code ?? "api_error";
    this.requestId = options.requestId;
    this.retryAfterSeconds = options.retryAfterSeconds;
    this.fieldErrors = options.fieldErrors;
  }
}

export function isAbortError(err: unknown): boolean {
  if (!err || typeof err !== "object") {
    return false;
  }
  const name = (err as { name?: unknown }).name;
  return name === "AbortError" || name === "TimeoutError";
}

export function getErrorMessage(err: unknown, fallback = "Something went wrong. Please try again."): string {
  if (err instanceof ApiClientError) {
    return err.message;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  if (typeof err === "string" && err.trim()) {
    return err;
  }
  return fallback;
}

interface RawErrorPayload {
  detail?: unknown;
  message?: unknown;
  error?: {
    code?: unknown;
    message?: unknown;
    request_id?: unknown;
    errors?: unknown;
  };
}

function defaultStatusMessage(status: number, fallback: string): string {
  if (status === 401) return "Your session has expired. Please sign in again.";
  if (status === 403) return "You do not have permission to perform this action.";
  if (status === 404) return "The requested resource was not found.";
  if (status === 429) return "Rate limit reached. Please wait a moment and try again.";
  if (status === 504) return "The request timed out. Please try again.";
  if (status >= 500) return fallback;
  return fallback;
}

function parseFieldErrors(raw: unknown): ApiFieldError[] | undefined {
  if (!Array.isArray(raw)) return undefined;
  const items: ApiFieldError[] = [];
  for (const entry of raw) {
    if (!entry || typeof entry !== "object") continue;
    const item = entry as Record<string, unknown>;
    const msg = typeof item.msg === "string" ? item.msg : typeof item.message === "string" ? item.message : "";
    if (!msg) continue;
    const field =
      typeof item.field === "string"
        ? item.field
        : Array.isArray(item.loc)
          ? item.loc.map(String).join(".")
          : "request";
    items.push({
      field,
      message: msg,
      type: typeof item.type === "string" ? item.type : "value_error",
    });
  }
  return items.length > 0 ? items : undefined;
}

export async function parseApiError(
  response: Response,
  fallbackMessage: string,
): Promise<ApiClientError> {
  const requestId = response.headers.get("x-request-id") ?? undefined;
  const retryAfterHeader = response.headers.get("retry-after");
  const retryAfterSeconds =
    retryAfterHeader && /^\d+$/.test(retryAfterHeader.trim())
      ? Number.parseInt(retryAfterHeader.trim(), 10)
      : undefined;

  const body = (await response.json().catch(() => null)) as RawErrorPayload | null;

  let code = `http_${response.status}`;
  let payloadRequestId = requestId;
  let fieldErrors: ApiFieldError[] | undefined;
  let message: string | undefined;

  if (body && typeof body === "object") {
    if (body.error && typeof body.error === "object") {
      if (typeof body.error.code === "string" && body.error.code) {
        code = body.error.code;
      }
      if (typeof body.error.request_id === "string" && body.error.request_id) {
        payloadRequestId = body.error.request_id;
      }
      if (typeof body.error.message === "string" && body.error.message.trim()) {
        message = body.error.message.trim();
      }
      fieldErrors = parseFieldErrors(body.error.errors);
    }

    if (!message && typeof body.detail === "string" && body.detail.trim()) {
      message = body.detail.trim();
    } else if (!message && Array.isArray(body.detail)) {
      fieldErrors = parseFieldErrors(body.detail);
      if (fieldErrors) {
        message = fieldErrors.map((e) => `${e.field}: ${e.message}`).join(", ");
      }
    } else if (!message && typeof body.message === "string" && body.message.trim()) {
      message = body.message.trim();
    }
  }

  return new ApiClientError(
    message || defaultStatusMessage(response.status, fallbackMessage),
    {
      status: response.status,
      code,
      requestId: payloadRequestId,
      retryAfterSeconds,
      fieldErrors,
    },
  );
}

export interface ApiRequestOptions extends RequestInit {
  fallbackError?: string;
  timeoutMs?: number;
}

export async function apiRequest(url: string, options: ApiRequestOptions = {}): Promise<Response> {
  const { fallbackError = "Request failed.", timeoutMs, signal, ...fetchInit } = options;

  let timeoutId: ReturnType<typeof setTimeout> | undefined;
  let controller: AbortController | undefined;
  let effectiveSignal = signal;

  if (timeoutMs && timeoutMs > 0) {
    controller = new AbortController();
    timeoutId = setTimeout(() => controller?.abort(), timeoutMs);
    effectiveSignal = signal
      ? AbortSignal.any([signal, controller.signal])
      : controller.signal;
  }

  try {
    const response = await fetch(url, {
      ...fetchInit,
      signal: effectiveSignal,
    });
    if (!response.ok) {
      throw await parseApiError(response, fallbackError);
    }
    return response;
  } catch (err) {
    if (err instanceof ApiClientError) {
      throw err;
    }
    if (isAbortError(err)) {
      if (controller?.signal.aborted && !signal?.aborted) {
        throw new ApiClientError("Request timed out. Please try again.", {
          status: 504,
          code: "request_timeout",
          cause: err,
        });
      }
      throw err;
    }
    throw new ApiClientError("Network error: unable to reach the server.", {
      status: 0,
      code: "network_error",
      cause: err,
    });
  } finally {
    if (timeoutId !== undefined) {
      clearTimeout(timeoutId);
    }
  }
}

export async function fetchJson<T>(url: string, options: ApiRequestOptions = {}): Promise<T> {
  const response = await apiRequest(url, options);
  try {
    return (await response.json()) as T;
  } catch (err) {
    throw new ApiClientError(
      options.fallbackError || "Server returned an invalid JSON response.",
      {
        status: response.status,
        code: "invalid_json_response",
        cause: err,
      },
    );
  }
}
