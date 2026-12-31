import { NextRequest, NextResponse } from "next/server";

import { handlers } from "@/auth";
import { checkBackendReachable } from "@/lib/backend";

async function guardAuthSignIn(
  req: NextRequest,
  handler: (req: NextRequest) => Promise<Response>,
): Promise<Response> {
  if (req.nextUrl.pathname.startsWith("/api/auth/signin")) {
    const backendOnline = await checkBackendReachable();
    if (!backendOnline) {
      return NextResponse.redirect(new URL("/backend-unavailable", req.url));
    }
  }
  return handler(req);
}

export async function GET(req: NextRequest): Promise<Response> {
  return guardAuthSignIn(req, handlers.GET);
}

export async function POST(req: NextRequest): Promise<Response> {
  return guardAuthSignIn(req, handlers.POST);
}
