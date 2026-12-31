import { NextRequest, NextResponse } from "next/server";

import { getBackendInternalUrl } from "@/auth";
import { getServerSession } from "@/lib/session";

const FORWARDED_METHODS_WITH_BODY = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const MAX_PROXY_BODY_BYTES = 16 * 1024 * 1024; // 16 MiB (15 MiB PDF + multipart overhead)
const UPSTREAM_TIMEOUT_MS = 120_000;
const SAFE_REQUEST_ID_RE = /^[A-Za-z0-9._-]{1,128}$/;
const SAFE_SEGMENT_RE = /^[A-Za-z0-9._-]+$/;

function sanitizeRequestId(raw: string | null): string {
  const trimmed = raw?.trim() ?? "";
  return SAFE_REQUEST_ID_RE.test(trimmed) ? trimmed : crypto.randomUUID();
}

function buildTargetPath(segments: string[], method: string): string | null {
  if (!segments.length) {
    return null;
  }
  for (const segment of segments) {
    if (!segment || segment === "." || segment === ".." || !SAFE_SEGMENT_RE.test(segment)) {
      return null;
    }
  }
  if (segments[0] === "health" && segments.length === 1 && method === "GET") {
    return "/health";
  }
  const normalized = segments[0] === "api" ? segments.slice(1) : segments;
  if (normalized.length >= 1 && normalized[0] === "candidate") {
    return `/api/${normalized.join("/")}`;
  }
  return null;
}

async function proxyRequest(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  const requestId = sanitizeRequestId(req.headers.get("x-request-id"));
  const session = await getServerSession();
  if (!session?.backendJwt) {
    return NextResponse.json(
      {
        detail: "Authentication required.",
        error: { code: "unauthorized", message: "Authentication required.", request_id: requestId },
      },
      { status: 401, headers: { "X-Request-ID": requestId } },
    );
  }

  const { path } = await context.params;
  const targetPath = buildTargetPath(path, req.method);
  if (!targetPath) {
    return NextResponse.json(
      {
        detail: "Invalid backend proxy path.",
        error: { code: "bad_request", message: "Invalid backend proxy path.", request_id: requestId },
      },
      { status: 400, headers: { "X-Request-ID": requestId } },
    );
  }

  const contentLengthHeader = req.headers.get("content-length");
  if (contentLengthHeader) {
    const declaredLength = Number.parseInt(contentLengthHeader, 10);
    if (Number.isFinite(declaredLength) && declaredLength > MAX_PROXY_BODY_BYTES) {
      return NextResponse.json(
        {
          detail: "Request payload exceeds maximum allowed size.",
          error: {
            code: "payload_too_large",
            message: "Request payload exceeds maximum allowed size.",
            request_id: requestId,
          },
        },
        { status: 413, headers: { "X-Request-ID": requestId } },
      );
    }
  }

  const targetUrl = `${getBackendInternalUrl()}${targetPath}${req.nextUrl.search}`;
  const headers = new Headers();
  headers.set("Authorization", `Bearer ${session.backendJwt}`);
  headers.set("X-Request-ID", requestId);

  const contentType = req.headers.get("content-type");
  if (contentType) {
    headers.set("Content-Type", contentType);
  }

  const accept = req.headers.get("accept");
  if (accept) {
    headers.set("Accept", accept);
  }

  const init: RequestInit = {
    method: req.method,
    headers,
    cache: "no-store",
    signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
  };

  try {
    if (FORWARDED_METHODS_WITH_BODY.has(req.method) && req.body) {
      const bodyBuf = await req.arrayBuffer();
      if (bodyBuf.byteLength > MAX_PROXY_BODY_BYTES) {
        return NextResponse.json(
          {
            detail: "Request payload exceeds maximum allowed size.",
            error: {
              code: "payload_too_large",
              message: "Request payload exceeds maximum allowed size.",
              request_id: requestId,
            },
          },
          { status: 413, headers: { "X-Request-ID": requestId } },
        );
      }
      init.body = bodyBuf;
    }

    const upstream = await fetch(targetUrl, init);
    const responseHeaders = new Headers();
    responseHeaders.set(
      "X-Request-ID",
      sanitizeRequestId(upstream.headers.get("x-request-id") || requestId),
    );
    const upstreamContentType = upstream.headers.get("content-type");
    if (upstreamContentType) {
      responseHeaders.set("Content-Type", upstreamContentType);
    }

    return new NextResponse(upstream.body, {
      status: upstream.status,
      headers: responseHeaders,
    });
  } catch (err) {
    const isTimeout =
      err instanceof Error && (err.name === "AbortError" || err.name === "TimeoutError");
    const status = isTimeout ? 504 : 502;
    const code = isTimeout ? "gateway_timeout" : "bad_gateway";
    const message = isTimeout
      ? "Upstream backend service timed out."
      : "Upstream backend service is unavailable.";

    console.error("Backend proxy error", { requestId, targetPath, error: err });
    return NextResponse.json(
      {
        detail: message,
        error: { code, message, request_id: requestId },
      },
      { status, headers: { "X-Request-ID": requestId } },
    );
  }
}

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyRequest(req, context);
}

export async function POST(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyRequest(req, context);
}

export async function PUT(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyRequest(req, context);
}

export async function PATCH(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyRequest(req, context);
}

export async function DELETE(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyRequest(req, context);
}
