export function getBackendInternalUrl(): string {
  return (
    process.env.BACKEND_INTERNAL_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://localhost:8000"
  ).replace(/\/+$/, "");
}

export function isBackendUnavailableStatus(status: number): boolean {
  return status === 0 || status === 402 || status === 502 || status === 503 || status === 504;
}

export class BackendUnavailableError extends Error {
  readonly status?: number;

  constructor(message = "Backend server is unreachable.", status?: number, cause?: unknown) {
    super(message, { cause });
    this.name = "BackendUnavailableError";
    this.status = status;
  }
}

export function isBackendUnavailableError(err: unknown): boolean {
  if (err instanceof BackendUnavailableError) {
    return true;
  }
  if (!err || typeof err !== "object") {
    return false;
  }
  const record = err as { name?: unknown; status?: unknown; code?: unknown; message?: unknown };
  if (record.name === "BackendUnavailableError") {
    return true;
  }
  if (typeof record.status === "number" && isBackendUnavailableStatus(record.status)) {
    return true;
  }
  if (record.code === "network_error" || record.code === "bad_gateway" || record.code === "gateway_timeout") {
    return true;
  }
  if (typeof record.message === "string") {
    const lower = record.message.toLowerCase();
    return (
      lower.includes("fetch failed") ||
      lower.includes("econnrefused") ||
      lower.includes("unable to reach") ||
      lower.includes("backend server is unreachable")
    );
  }
  return false;
}

export async function checkBackendReachable(timeoutMs = 3500): Promise<boolean> {
  const baseUrl = getBackendInternalUrl();
  try {
    const pingRes = await fetch(`${baseUrl}/ping`, {
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (pingRes.ok) {
      return true;
    }
    if (pingRes.status === 404) {
      const healthRes = await fetch(`${baseUrl}/health`, {
        cache: "no-store",
        signal: AbortSignal.timeout(timeoutMs),
      });
      return !isBackendUnavailableStatus(healthRes.status);
    }
    return !isBackendUnavailableStatus(pingRes.status);
  } catch {
    return false;
  }
}
