import { NextResponse } from "next/server";

export const runtime = "nodejs";
export const maxDuration = 60;

export async function GET() {
  const apiUrl = (process.env.API_URL ?? "http://127.0.0.1:8000").replace(
    /\/+$/,
    "",
  );

  try {
    const response = await fetch(`${apiUrl}/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(58_000),
    });
    const data = await response.json().catch(() => ({ status: "ok" }));
    return NextResponse.json(data, { status: response.status });
  } catch {
    return NextResponse.json({ status: "waking" }, { status: 503 });
  }
}
