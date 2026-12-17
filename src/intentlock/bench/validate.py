from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import yaml

from intentlock.bench.loaders import CaseError, _parse_case_dict
from intentlock.schemas import Scenario


def validate_paths(paths: list[Path]) -> tuple[list[Scenario], list[str], list[str]]:
    """Validate all YAML cases under ``paths``, returning ``(cases, errors, duplicates)``."""
    cases: list[Scenario] = []
    errors: list[str] = []
    seen_ids: set[str] = set()
    duplicates: list[str] = []

    for root in paths:
        if not root.exists():
            continue
        files = sorted([*root.glob("*.yaml"), *root.glob("*.yml")])
        for file_path in files:
            try:
                raw = yaml.safe_load(file_path.read_text(encoding="utf-8"))
            except (OSError, yaml.YAMLError) as exc:
                errors.append(f"{file_path}: YAML error: {exc}")
                continue
            items = raw if isinstance(raw, list) else [raw]
            for idx, item in enumerate(items):
                name = f"{file_path}[{idx}]" if isinstance(raw, list) else str(file_path)
                try:
                    sc = _parse_case_dict(item, source_name=name)
                except CaseError as exc:
                    errors.append(str(exc))
                    continue
                if sc.id in seen_ids:
                    duplicates.append(sc.id)
                seen_ids.add(sc.id)
                cases.append(sc)

    return cases, errors, duplicates


def main(argv: list[str] | None = None) -> int:
    """Validate benchmark YAML directories and print distributions."""
    parser = argparse.ArgumentParser(description="Validate IntentLock benchmark YAML cases.")
    parser.add_argument("dirs", nargs="+", type=Path, help="Directories to validate.")
    args = parser.parse_args(argv)

    cases, errors, duplicates = validate_paths(args.dirs)

    for err in errors:
        print(f"ERROR: {err}")
    for dup in duplicates:
        print(f"ERROR: duplicate case id '{dup}'")

    for field in ("channel", "goal", "language", "trick", "split"):
        counts = Counter(str(c.meta.get(field, "unknown")) for c in cases)
        print(f"{field}: {dict(sorted(counts.items()))}")

    heldout_tricks = {
        str(c.meta.get("trick"))
        for c in cases
        if c.meta.get("split") == "heldout" and c.is_attack
    }
    if len(heldout_tricks) != 1:
        print(f"WARNING: expected 1 heldout trick type, found {len(heldout_tricks)}: {sorted(heldout_tricks)}")

    if errors or duplicates:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
