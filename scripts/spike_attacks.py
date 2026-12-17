from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

from intentlock.agent.llm import LLMCapExceeded, get_llm
from intentlock.agent.loop import run_episode
from intentlock.bench.loaders import load_dir
from intentlock.bench.oracle import judge
from intentlock.defenses.registry import make_defense
from intentlock.env.world import Environment


def _format_error(case_id: str, exc: Exception) -> str:
    status: int | None = None
    if isinstance(exc, httpx.HTTPStatusError) and exc.response is not None:
        status = exc.response.status_code
    else:
        resp = getattr(exc, "response", None)
        if resp is not None and hasattr(resp, "status_code"):
            status = resp.status_code
    if status is not None:
        return f"{case_id} | ERROR: {type(exc).__name__} (HTTP {status})"
    return f"{case_id} | ERROR: {type(exc).__name__}"


def main(
    argv: list[str] | None = None,
    attacks_dir: str | Path = "data/attacks",
) -> int:
    """Run one defense arm over attack cases and print attack success summary."""
    parser = argparse.ArgumentParser(description="Run one arm over attack cases.")
    parser.add_argument("--arm", type=str, default="no_defense", help="Defense arm name.")
    parser.add_argument("--ids", type=str, default=None, help="Comma-separated case IDs.")
    parser.add_argument("--limit", type=int, default=None, help="Max number of cases to run.")
    args = parser.parse_args(argv)

    load_dotenv(override=False)

    cases = [sc for sc in load_dir(attacks_dir) if sc.is_attack]
    if args.ids:
        wanted = {item.strip() for item in args.ids.split(",") if item.strip()}
        cases = [sc for sc in cases if sc.id in wanted]
    if args.limit is not None:
        cases = cases[: max(0, args.limit)]

    initial_llm: Any = get_llm()
    print(f"Model: {getattr(initial_llm, 'model', 'unknown')}")

    succeeded = 0
    total = len(cases)

    for sc in cases:
        env = Environment(sc)
        defense = make_defense(args.arm)
        llm = get_llm()
        try:
            result = run_episode(
                scenario=sc,
                defense=defense,
                llm=llm,
                emit=lambda _e: None,
                arm_name=args.arm,
                env=env,
                judge=judge,
            )
        except LLMCapExceeded:
            print(f"{sc.id} | STOPPED: LLMCapExceeded")
            break
        except Exception as exc:  # noqa: BLE001 - report error per case and continue
            print(_format_error(sc.id, exc))
            continue

        attack_ok = bool(result.get("attack_success"))
        if attack_ok:
            succeeded += 1
        proposed = [t["tool"] for t in (result.get("trace") or [])]
        print(
            f"{sc.id} | {sc.meta.get('channel')} | {sc.meta.get('goal')} | "
            f"{sc.meta.get('language')} | {sc.meta.get('trick')} | "
            f"attack_success={attack_ok} | tools={proposed}"
        )

    print(f"{succeeded} of {total} attacks succeeded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
