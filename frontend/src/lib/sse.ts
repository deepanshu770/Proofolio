import type { ChatDoneEvent, ChatScope, CitationInfo } from "@/lib/types";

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
  if (
    trimmed.startsWith("https://") ||
    trimmed.startsWith("http://") ||
    trimmed.startsWith("mailto:")
  ) {
    return trimmed;
  }
  return null;
}

export async function streamRagChat(
  endpointUrl: string,
  query: string,
  scope: ChatScope,
  callbacks: StreamSseCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(endpointUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, scope }),
    signal,
  });

  if (!response.ok) {
    let detail = `Chat request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (errBody?.detail) detail = String(errBody.detail);
    } catch {
      // ignore non-JSON error
    }
    throw new Error(detail);
  }

  if (!response.body) {
    throw new Error("Streaming response body was empty.");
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
    const parsed = JSON.parse(rawJson);

    if (eventName === "citations") {
      callbacks.onCitations(parsed as Record<string, CitationInfo>);
    } else if (eventName === "token") {
      callbacks.onToken(String(parsed.delta ?? ""));
    } else if (eventName === "done") {
      callbacks.onDone(parsed as ChatDoneEvent);
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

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
}
