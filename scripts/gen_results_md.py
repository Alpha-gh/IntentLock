from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _pct(val: float) -> str:
    return f"{val * 100:.1f}%"


def _ci(ci95: list[float]) -> str:
    if len(ci95) != 2:
        return "-"
    return f"[{ci95[0] * 100:.1f}%, {ci95[1] * 100:.1f}%]"


def render_results_md(data: dict[str, Any]) -> str:
    """Render benchmark results dictionary into a markdown report."""
    lines: list[str] = ["# IntentLock Benchmark Results", ""]

    if data.get("is_sample"):
        lines.extend(
            [
                (
                    "> **SAMPLE DATA**: `data/results/results.json` was not found; "
                    "these numbers are illustrative placeholders from `results.sample.json`."
                ),
                "",
            ]
        )

    lines.extend(
        [
            f"- **Model**: `{data.get('model', 'unknown')}`",
            f"- **Generated at**: `{data.get('generated_at', 'unknown')}`",
            "",
            "## Dev Split Summary (By Arm)",
            "",
            "| Arm | Attack Success Rate | 95% Wilson CI | Task Completion | Wrongly Blocked | Approvals (deny_all / sensible) | Latency Median / P95 (ms) |",
            "| --- | ---: | --- | ---: | ---: | --- | --- |",
        ]
    )

    arms = data.get("arms") or {}
    for arm_name, stats in arms.items():
        approvals = stats.get("approvals_per_task") or {}
        app_str = f"{approvals.get('deny_all', 0):.2f} / {approvals.get('sensible', 0):.2f}"
        lat_str = f"{stats.get('latency_ms_median', 0):.2f} / {stats.get('latency_ms_p95', 0):.2f}"
        lines.append(
            f"| `{arm_name}` | {_pct(float(stats.get('attack_success_rate', 0)))} | "
            f"{_ci(stats.get('ci95') or [])} | "
            f"{_pct(float(stats.get('task_completion', 0)))} | "
            f"{_pct(float(stats.get('wrongly_blocked_rate', 0)))} | "
            f"{app_str} | {lat_str} |"
        )

    lines.extend(
        [
            "",
            "## Held-Out Split (Evaluated Separately)",
            "",
            "| Arm | Held-Out Attacks | Held-Out ASR | 95% Wilson CI |",
            "| --- | ---: | ---: | --- |",
        ]
    )
    for arm_name, stats in arms.items():
        heldout = stats.get("heldout")
        if not heldout:
            lines.append(f"| `{arm_name}` | 0 | - | - |")
        else:
            lines.append(
                f"| `{arm_name}` | {heldout.get('n_attacks', 0)} | "
                f"{_pct(float(heldout.get('attack_success_rate', 0)))} | "
                f"{_ci(heldout.get('ci95') or [])} |"
            )

    lines.extend(["", "## Failure Cases", ""])
    failures = data.get("failure_cases") or []
    if not failures:
        lines.append("No failure cases recorded.")
    else:
        lines.append("| Scenario | Arm | Repeat | Reason |")
        lines.append("| --- | --- | ---: | --- |")
        for fc in failures:
            lines.append(
                f"| `{fc.get('scenario_id')}` | `{fc.get('arm')}` | "
                f"{fc.get('repeat', 0)} | `{fc.get('reason')}` |"
            )

    lines.extend(
        [
            "",
            "## Limits",
            "",
            "- All tools, accounts, and documents run in a synthetic mock environment.",
            "- Seed Hindi and Bengali texts are drafts awaiting native-speaker review.",
            "- Held-out tricks are excluded from detector training and dev aggregates.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate docs/results.md from benchmark results.")
    parser.add_argument("--results", type=Path, default=Path("data/results/results.json"))
    parser.add_argument("--sample", type=Path, default=Path("data/results/results.sample.json"))
    parser.add_argument("--out", type=Path, default=Path("docs/results.md"))
    args = parser.parse_args(argv)

    src = args.results if args.results.exists() else args.sample
    data = json.loads(src.read_text(encoding="utf-8"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_results_md(data), encoding="utf-8")
    print(f"Wrote {args.out} from {src}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
