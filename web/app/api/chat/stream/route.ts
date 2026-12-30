import { NextResponse } from "next/server";
import { cookies } from "next/headers";
import { AUTH_COOKIE_NAME, parseSessionToken } from "@/lib/auth";

export const runtime = "nodejs";
export const maxDuration = 60;

export async function POST(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(AUTH_COOKIE_NAME)?.value;
  const user = token ? parseSessionToken(token) : null;

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { detail: "Request body must be valid JSON." },
      { status: 400 },
    );
  }

  if (
    typeof body !== "object" ||
    body === null ||
    !("message" in body) ||
    typeof body.message !== "string" ||
    !body.message.trim()
  ) {
    return NextResponse.json(
      { detail: "A non-empty message is required." },
      { status: 422 },
    );
  }

  const threadId =
    "thread_id" in body && typeof body.thread_id === "string"
      ? body.thread_id
      : undefined;

  const apiUrl = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(
    /\/+$/,
    "",
  );

  try {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (user) {
      headers["X-User-Email"] = user.email;
      headers["X-User-Name"] = user.name;
      headers["X-User-Role"] = user.role;
    }

    const upstream = await fetch(`${apiUrl}/chat/stream`, {
      method: "POST",
      headers,
      body: JSON.stringify({ message: body.message, thread_id: threadId }),
      cache: "no-store",
      signal: AbortSignal.timeout(58_000),
    });

    if (!upstream.ok || !upstream.body) {
      return NextResponse.json(
        {
          detail:
            upstream.status === 502 || upstream.status === 504
              ? "The backend is waking up from sleep. Please retry in a few seconds."
              : `Backend returned an unexpected response (HTTP ${upstream.status}).`,
        },
        { status: upstream.status >= 400 ? upstream.status : 502 },
      );
    }

    return new Response(upstream.body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        Connection: "keep-alive",
      },
    });
  } catch (error) {
    const detail =
      error instanceof Error && error.name === "TimeoutError"
        ? "The API request timed out. Please try again."
        : `Could not reach the FastAPI backend at ${apiUrl}. Make sure it is running.`;

    return NextResponse.json({ detail }, { status: 503 });
  }
}
