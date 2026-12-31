import { ApiClientError, apiRequest } from "@/lib/api-error";
import type { ChatDoneEvent, ChatHistoryMessage, ChatScope, CitationInfo } from "@/lib/types";

export interface StreamSseCallbacks {
  onCitations: (citations: Record<string, CitationInfo>) => void;
  onToken: (delta: string) => void;
  onDone: (done: ChatDoneEvent) => void;
}

export function getPublicApiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");
}

export function sanitizeExternalHref(url?: string | null): string | null {
  if (!url) return null;
  const trimmed = url.trim();
  if (!trimmed || /[\u0000-\u001f\u007f]/.test(trimmed)) {
    return null;
  }
  try {
    const parsed = new URL(trimmed);
    if (
      parsed.protocol === "https:" ||
      parsed.protocol === "http:" ||
      parsed.protocol === "mailto:"
    ) {
      return trimmed;
    }
  } catch {
    return null;
  }
  return null;
}

export async function streamRagChat(
  endpointUrl: string,
  query: string,
  scope: ChatScope,
  callbacks: StreamSseCallbacks,
  signal?: AbortSignal,
  history: ChatHistoryMessage[] = [],
): Promise<void> {
  const response = await apiRequest(endpointUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(history.length > 0 ? { query, scope, history } : { query, scope }),
    signal,
    fallbackError: "Chat request failed.",
  });

  if (!response.body) {
    throw new ApiClientError("Streaming response body was empty.", {
      status: 502,
      code: "empty_stream",
    });
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const processBlock = (block: string) => {
    const trimmed = block.trim();
    if (!trimmed) return;

    let eventName = "";
    const dataLines: string[] = [];

    for (const line of trimmed.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }

    if (!eventName || !dataLines.length) return;
    const rawJson = dataLines.join("\n");
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(rawJson) as Record<string, unknown>;
    } catch (err) {
      throw new ApiClientError("Received malformed streaming event from server.", {
        status: 502,
        code: "malformed_sse_frame",
        cause: err,
      });
    }

    if (eventName === "citations") {
      callbacks.onCitations(parsed as unknown as Record<string, CitationInfo>);
    } else if (eventName === "token") {
      callbacks.onToken(String(parsed.delta ?? ""));
    } else if (eventName === "error") {
      throw new ApiClientError(
        typeof parsed.message === "string" && parsed.message
          ? parsed.message
          : "Streaming response failed.",
        {
          status: 502,
          code: typeof parsed.code === "string" ? parsed.code : "stream_error",
        },
      );
    } else if (eventName === "done") {
      callbacks.onDone(parsed as unknown as ChatDoneEvent);
    }
  };

  let streamCompleted = false;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        streamCompleted = true;
        break;
      }

      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() ?? "";
      for (const part of parts) {
        processBlock(part);
      }
    }

    if (buffer.trim()) {
      processBlock(buffer);
    }
  } finally {
    if (!streamCompleted) {
      await reader.cancel().catch(() => {});
    }
    reader.releaseLock();
  }
}
