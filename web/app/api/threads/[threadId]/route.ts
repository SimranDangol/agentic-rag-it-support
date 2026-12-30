import { NextResponse } from "next/server";

export const runtime = "nodejs";

function getApiUrl(): string {
  return (process.env.API_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");
}

export async function GET(
  _request: Request,
  context: { params: Promise<{ threadId: string }> },
) {
  const { threadId } = await context.params;
  const apiUrl = getApiUrl();
  try {
    const res = await fetch(
      `${apiUrl}/threads/${encodeURIComponent(threadId)}`,
      { cache: "no-store", signal: AbortSignal.timeout(10_000) },
    );
    const data: unknown = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json(
      { thread_id: threadId, messages: [] },
      { status: 200 },
    );
  }
}

export async function DELETE(
  _request: Request,
  context: { params: Promise<{ threadId: string }> },
) {
  const { threadId } = await context.params;
  const apiUrl = getApiUrl();
  try {
    const res = await fetch(
      `${apiUrl}/threads/${encodeURIComponent(threadId)}`,
      { method: "DELETE", cache: "no-store", signal: AbortSignal.timeout(10_000) },
    );
    const data: unknown = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json({ deleted: false, thread_id: threadId }, { status: 503 });
  }
}
