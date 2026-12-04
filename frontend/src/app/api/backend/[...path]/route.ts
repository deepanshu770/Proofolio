import { NextRequest, NextResponse } from "next/server";

import { auth } from "@/auth";

const FORWARDED_METHODS_WITH_BODY = new Set(["POST", "PUT", "PATCH", "DELETE"]);

function getBackendBaseUrl(): string {
  return (
    process.env.BACKEND_INTERNAL_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://localhost:8000"
  ).replace(/\/+$/, "");
}

function buildTargetPath(segments: string[]): string | null {
  if (!segments.length) {
    return null;
  }
  for (const segment of segments) {
    if (!segment || segment === "." || segment === ".." || segment.includes("\\")) {
      return null;
    }
  }
  if (segments[0] === "health" && segments.length === 1) {
    return "/health";
  }
  if (segments[0] === "api") {
    return `/${segments.join("/")}`;
  }
  return `/api/${segments.join("/")}`;
}

async function proxyRequest(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  const requestId = req.headers.get("x-request-id")?.trim() || crypto.randomUUID();
  const session = await auth();
  if (!session?.backendJwt) {
    return NextResponse.json(
      { detail: "Authentication required." },
      { status: 401, headers: { "X-Request-ID": requestId } },
    );
  }

  const { path } = await context.params;
  const targetPath = buildTargetPath(path);
  if (!targetPath) {
    return NextResponse.json(
      { detail: "Invalid backend proxy path." },
      { status: 400, headers: { "X-Request-ID": requestId } },
    );
  }

  const targetUrl = `${getBackendBaseUrl()}${targetPath}${req.nextUrl.search}`;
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
  };

  try {
    if (FORWARDED_METHODS_WITH_BODY.has(req.method) && req.body) {
      init.body = await req.arrayBuffer();
    }

    const upstream = await fetch(targetUrl, init);
    const responseHeaders = new Headers();
    responseHeaders.set("X-Request-ID", upstream.headers.get("x-request-id") || requestId);
    const upstreamContentType = upstream.headers.get("content-type");
    if (upstreamContentType) {
      responseHeaders.set("Content-Type", upstreamContentType);
    }

    return new NextResponse(upstream.body, {
      status: upstream.status,
      headers: responseHeaders,
    });
  } catch (err) {
    return NextResponse.json(
      { detail: err instanceof Error ? err.message : "Backend proxy request failed." },
      { status: 502, headers: { "X-Request-ID": requestId } },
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
