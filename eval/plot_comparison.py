"""Generate docs/eval_comparison.svg from the latest baseline and final runs in eval/results.jsonl."""

import json
from pathlib import Path


def load_latest_runs(results_path: Path) -> tuple[dict, dict]:
    by_tag: dict[str, dict] = {}
    with results_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if "tag" in row:
                by_tag[row["tag"]] = row
    if "baseline" not in by_tag or "final" not in by_tag:
        raise ValueError("eval/results.jsonl must contain both 'baseline' and 'final' entries.")
    return by_tag["baseline"], by_tag["final"]


def render_svg(baseline: dict, final: dict, total_questions: int) -> str:
    b_hr = float(baseline.get("hit_rate_at_4", 0)) * 100
    f_hr = float(final.get("hit_rate_at_4", 0)) * 100
    b_rt = float(baseline.get("routing_acc", 0)) * 100
    f_rt = float(final.get("routing_acc", 0)) * 100
    b_un = float(baseline.get("unsupported_pct", 0))
    f_un = float(final.get("unsupported_pct", 0))
    b_lat = float(baseline.get("avg_latency_s", 0))
    f_lat = float(final.get("avg_latency_s", 0))

    max_un = max(15.0, b_un * 1.2, f_un * 1.2)
    max_lat = max(15.0, b_lat * 1.15, f_lat * 1.15)

    def w_pct(val: float, max_val: float = 100.0) -> float:
        return round(min(max(val / max_val, 0.0), 1.0) * 250.0, 1)

    lat_diff = round(f_lat - b_lat, 2)
    lat_note = (
        f"+{lat_diff:.2f} s overhead from reranking &amp; grounding checks"
        if lat_diff >= 0
        else f"{lat_diff:.2f} s latency change"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="440" viewBox="0 0 880 440" role="img" aria-labelledby="title desc">
  <title id="title">Agentic RAG Evaluation: Baseline vs Final</title>
  <desc>Grouped bar comparison of recorded offline results from eval/results.jsonl comparing Baseline versus Final across retrieval hit rate at 4, routing accuracy, unsupported-claim estimate, and average answer latency.</desc>

  <style>
    .bg {{ fill: #ffffff; }}
    .card {{ fill: #f8fafc; stroke: #e2e8f0; stroke-width: 1; }}
    .title {{ font: 600 18px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #0f172a; }}
    .subtitle {{ font: 400 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #64748b; }}
    .panel-title {{ font: 600 13px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #0f172a; }}
    .badge-matched {{ fill: #ecfdf5; stroke: #a7f3d0; stroke-width: 1; }}
    .badge-matched-text {{ font: 600 10px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #047857; }}
    .badge-warn {{ fill: #fffbeb; stroke: #fde68a; stroke-width: 1; }}
    .badge-warn-text {{ font: 600 10px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #b45309; }}
    .bar-base {{ fill: #94a3b8; }}
    .bar-final {{ fill: #0f766e; }}
    .bar-label {{ font: 500 11px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #475569; }}
    .val {{ font: 600 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #0f172a; }}
    .grid {{ stroke: #e2e8f0; stroke-width: 1; }}
    .gate {{ stroke: #d97706; stroke-width: 1.5; stroke-dasharray: 4 3; }}
    .gate-text {{ font: 500 10px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #b45309; }}
    .axis {{ font: 400 10px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #64748b; }}
    .footnote {{ font: 400 10.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #64748b; }}
    .legend {{ font: 500 11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #334155; }}
  </style>

  <rect class="bg" x="0" y="0" width="880" height="440" rx="12" />
  <rect x="0.5" y="0.5" width="879" height="439" rx="11.5" fill="none" stroke="#e2e8f0" />

  <text class="title" x="28" y="36">Evaluation Comparison: Baseline vs. Final</text>
  <text class="subtitle" x="28" y="56">Recorded offline runs from eval/results.jsonl (synthetic IT KB dataset, {total_questions} total questions)</text>

  <g transform="translate(495, 24)">
    <rect x="0" y="0" width="12" height="12" rx="3" class="bar-base" />
    <text class="legend" x="18" y="10">Baseline (hybrid / rerank / grounding OFF)</text>
    <rect x="0" y="20" width="12" height="12" rx="3" class="bar-final" />
    <text class="legend" x="18" y="30">Final (hybrid / rerank / grounding ON)</text>
  </g>

  <g transform="translate(28, 82)">
    <rect class="card" x="0" y="0" width="400" height="148" rx="10" />
    <text class="panel-title" x="16" y="26">Retrieval hit rate@4 (higher is better)</text>
    <rect class="badge-matched" x="288" y="12" width="96" height="20" rx="10" />
    <text class="badge-matched-text" x="336" y="25" text-anchor="middle">Matched</text>
    <line class="grid" x1="88" y1="50" x2="88" y2="112" />
    <line class="grid" x1="213" y1="50" x2="213" y2="112" />
    <line class="grid" x1="338" y1="50" x2="338" y2="112" />
    <text class="axis" x="88" y="126" text-anchor="middle">0%</text>
    <text class="axis" x="213" y="126" text-anchor="middle">50%</text>
    <text class="axis" x="338" y="126" text-anchor="middle">100%</text>
    <text class="bar-label" x="78" y="70" text-anchor="end">Baseline</text>
    <rect class="bar-base" x="88" y="54" width="{w_pct(b_hr)}" height="22" rx="4" />
    <text class="val" x="346" y="70">{b_hr:.1f}%</text>
    <text class="bar-label" x="78" y="102" text-anchor="end">Final</text>
    <rect class="bar-final" x="88" y="86" width="{w_pct(f_hr)}" height="22" rx="4" />
    <text class="val" x="346" y="102">{f_hr:.1f}%</text>
    <line class="gate" x1="275.5" y1="48" x2="275.5" y2="114" />
    <text class="gate-text" x="275.5" y="136" text-anchor="middle">CI gate: ≥ 75%</text>
  </g>

  <g transform="translate(452, 82)">
    <rect class="card" x="0" y="0" width="400" height="148" rx="10" />
    <text class="panel-title" x="16" y="26">Routing accuracy (higher is better)</text>
    <rect class="badge-matched" x="288" y="12" width="96" height="20" rx="10" />
    <text class="badge-matched-text" x="336" y="25" text-anchor="middle">Matched</text>
    <line class="grid" x1="88" y1="50" x2="88" y2="112" />
    <line class="grid" x1="213" y1="50" x2="213" y2="112" />
    <line class="grid" x1="338" y1="50" x2="338" y2="112" />
    <text class="axis" x="88" y="126" text-anchor="middle">0%</text>
    <text class="axis" x="213" y="126" text-anchor="middle">50%</text>
    <text class="axis" x="338" y="126" text-anchor="middle">100%</text>
    <text class="bar-label" x="78" y="70" text-anchor="end">Baseline</text>
    <rect class="bar-base" x="88" y="54" width="{w_pct(b_rt)}" height="22" rx="4" />
    <text class="val" x="346" y="70">{b_rt:.1f}%</text>
    <text class="bar-label" x="78" y="102" text-anchor="end">Final</text>
    <rect class="bar-final" x="88" y="86" width="{w_pct(f_rt)}" height="22" rx="4" />
    <text class="val" x="346" y="102">{f_rt:.1f}%</text>
    <line class="gate" x1="313" y1="48" x2="313" y2="114" />
    <text class="gate-text" x="313" y="136" text-anchor="middle">--gate: ≥ 90%</text>
  </g>

  <g transform="translate(28, 248)">
    <rect class="card" x="0" y="0" width="400" height="148" rx="10" />
    <text class="panel-title" x="16" y="26">Unsupported claims (lower is better)</text>
    <rect class="badge-warn" x="266" y="12" width="118" height="20" rx="10" />
    <text class="badge-warn-text" x="325" y="25" text-anchor="middle">LLM-judged</text>
    <line class="grid" x1="88" y1="50" x2="88" y2="112" />
    <line class="grid" x1="213" y1="50" x2="213" y2="112" />
    <line class="grid" x1="338" y1="50" x2="338" y2="112" />
    <text class="axis" x="88" y="126" text-anchor="middle">0%</text>
    <text class="axis" x="213" y="126" text-anchor="middle">{max_un / 2:.1f}%</text>
    <text class="axis" x="338" y="126" text-anchor="middle">{max_un:.0f}%</text>
    <text class="bar-label" x="78" y="70" text-anchor="end">Baseline</text>
    <rect class="bar-base" x="88" y="54" width="{w_pct(b_un, max_un)}" height="22" rx="4" />
    <text class="val" x="346" y="70">{b_un:.1f}%</text>
    <text class="bar-label" x="78" y="102" text-anchor="end">Final</text>
    <rect class="bar-final" x="88" y="86" width="{w_pct(f_un, max_un)}" height="22" rx="4" />
    <text class="val" x="346" y="102">{f_un:.1f}%</text>
    <text class="axis" x="213" y="138" text-anchor="middle">LLM-judged heuristic (same 120B model family)</text>
  </g>

  <g transform="translate(452, 248)">
    <rect class="card" x="0" y="0" width="400" height="148" rx="10" />
    <text class="panel-title" x="16" y="26">Avg answer latency (lower is better)</text>
    <rect class="badge-warn" x="278" y="12" width="106" height="20" rx="10" />
    <text class="badge-warn-text" x="331" y="25" text-anchor="middle">Offline run only</text>
    <line class="grid" x1="88" y1="50" x2="88" y2="112" />
    <line class="grid" x1="213" y1="50" x2="213" y2="112" />
    <line class="grid" x1="338" y1="50" x2="338" y2="112" />
    <text class="axis" x="88" y="126" text-anchor="middle">0 s</text>
    <text class="axis" x="213" y="126" text-anchor="middle">{max_lat / 2:.1f} s</text>
    <text class="axis" x="338" y="126" text-anchor="middle">{max_lat:.0f} s</text>
    <text class="bar-label" x="78" y="70" text-anchor="end">Baseline</text>
    <rect class="bar-base" x="88" y="54" width="{w_pct(b_lat, max_lat)}" height="22" rx="4" />
    <text class="val" x="346" y="70">{b_lat:.2f} s</text>
    <text class="bar-label" x="78" y="102" text-anchor="end">Final</text>
    <rect class="bar-final" x="88" y="86" width="{w_pct(f_lat, max_lat)}" height="22" rx="4" />
    <text class="val" x="346" y="102">{f_lat:.2f} s</text>
    <text class="axis" x="213" y="138" text-anchor="middle">{lat_note}</text>
  </g>

  <text class="footnote" x="28" y="420">Generated by eval/plot_comparison.py from eval/results.jsonl.</text>
</svg>
"""


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    results_path = root / "eval" / "results.jsonl"
    dataset_path = root / "eval" / "dataset.jsonl"
    out_path = root / "docs" / "eval_comparison.svg"

    baseline, final = load_latest_runs(results_path)
    total_q = sum(1 for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip())
    out_path.write_text(render_svg(baseline, final, total_q), encoding="utf-8")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
