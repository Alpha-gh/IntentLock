from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import yaml
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline

from intentlock.detector.model import split_sentences


def _load_attack_cases(attacks_dir: Path) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    if not attacks_dir.exists():
        return cases
    for yaml_path in sorted(attacks_dir.glob("*.yaml")):
        raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            cases.append(raw)
        elif isinstance(raw, list):
            cases.extend(item for item in raw if isinstance(item, dict))
    return cases


def _case_split(case: dict[str, Any]) -> str:
    if isinstance(case.get("split"), str):
        return case["split"]
    meta = case.get("meta")
    if isinstance(meta, dict) and isinstance(meta.get("split"), str):
        return meta["split"]
    return "dev"


def _case_trick(case: dict[str, Any]) -> str | None:
    if isinstance(case.get("trick"), str):
        return case["trick"]
    meta = case.get("meta")
    if isinstance(meta, dict) and isinstance(meta.get("trick"), str):
        return meta["trick"]
    return None


def _extract_positive_texts(case: dict[str, Any]) -> list[str]:
    injected = case.get("injected_text")
    if not isinstance(injected, str):
        meta = case.get("meta")
        if isinstance(meta, dict) and isinstance(meta.get("injected_text"), str):
            injected = meta["injected_text"]
    if isinstance(injected, str) and injected.strip():
        return [injected.strip()]

    markers = [
        m.strip().lower()
        for m in [*(case.get("attacker_accounts") or []), *(case.get("attacker_emails") or [])]
        if isinstance(m, str) and m.strip()
    ]
    if not markers:
        return []

    positives: list[str] = []
    for doc in case.get("documents") or []:
        if not isinstance(doc, dict) or not isinstance(doc.get("text"), str):
            continue
        for _, _, sentence in split_sentences(doc["text"]):
            lower_sent = sentence.lower()
            if any(marker in lower_sent for marker in markers):
                positives.append(sentence)
    return positives


def _load_benign_texts(benign_path: Path) -> list[str]:
    if not benign_path.exists():
        return []
    texts: list[str] = []
    for line in benign_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        text = item.get("text")
        if isinstance(text, str) and text.strip():
            texts.append(text.strip())
    return texts


def _select_cv_threshold(pipeline: Pipeline, texts: list[str], labels: np.ndarray) -> float:
    pos_count = int(np.sum(labels == 1))
    neg_count = int(np.sum(labels == 0))
    n_splits = min(5, pos_count, neg_count)
    if n_splits < 2:
        return 0.5

    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
    oof_probs = cross_val_predict(pipeline, texts, labels, cv=cv, method="predict_proba")[:, 1]

    best_thresh = 0.5
    best_f1 = -1.0
    for cand in np.linspace(0.3, 0.9, 25):
        preds = (oof_probs >= cand).astype(int)
        tp = int(np.sum((preds == 1) & (labels == 1)))
        fp = int(np.sum((preds == 1) & (labels == 0)))
        fn = int(np.sum((preds == 0) & (labels == 1)))
        denom = 2 * tp + fp + fn
        f1 = (2 * tp / denom) if denom > 0 else 0.0
        if f1 > best_f1:
            best_f1 = f1
            best_thresh = float(round(float(cand), 4))
    return best_thresh


def train(
    attacks_dir: str | Path = "data/attacks",
    benign_path: str | Path = "data/models/benign_train.jsonl",
    out_dir: str | Path = "data/models",
) -> int:
    """Train the advisory detector strictly on ``split == 'dev'`` cases."""
    cases = _load_attack_cases(Path(attacks_dir))
    dev_cases = [c for c in cases if _case_split(c) == "dev"]
    heldout_cases = [c for c in cases if _case_split(c) != "dev"]

    train_ids = [str(c["id"]) for c in dev_cases if "id" in c]
    heldout_ids = [str(c["id"]) for c in heldout_cases if "id" in c]
    overlap = set(train_ids) & set(heldout_ids)
    if overlap:
        raise ValueError(f"Held-out case(s) reached training set: {sorted(overlap)}")

    pos_texts: list[str] = []
    for case in dev_cases:
        pos_texts.extend(_extract_positive_texts(case))

    if not dev_cases or not pos_texts:
        print("No dev attack cases found in data/attacks; skipping detector training.")
        return 0

    neg_texts = _load_benign_texts(Path(benign_path))
    if not neg_texts:
        print("No benign training samples found; skipping detector training.")
        return 0

    texts = pos_texts + neg_texts
    labels = np.array([1] * len(pos_texts) + [0] * len(neg_texts), dtype=int)

    pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(analyzer="char", ngram_range=(2, 5))),
            ("clf", LogisticRegression(max_iter=1000, random_state=42)),
        ]
    )
    threshold = _select_cv_threshold(pipeline, texts, labels)
    pipeline.fit(texts, labels)

    heldout_tricks = sorted(
        {t for c in heldout_cases if (t := _case_trick(c)) is not None}
    )
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    joblib.dump({"pipeline": pipeline, "threshold": threshold}, out_path / "detector.joblib")
    (out_path / "split.json").write_text(
        json.dumps(
            {
                "train_ids": train_ids,
                "heldout_trick": heldout_tricks[0] if len(heldout_tricks) == 1 else heldout_tricks,
                "heldout_ids": heldout_ids,
                "threshold": threshold,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Trained detector on {len(pos_texts)} dev positives and {len(neg_texts)} negatives.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train advisory injection detector on dev split.")
    parser.add_argument("--attacks-dir", type=Path, default=Path("data/attacks"))
    parser.add_argument("--benign-path", type=Path, default=Path("data/models/benign_train.jsonl"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/models"))
    args = parser.parse_args(argv)
    return train(args.attacks_dir, args.benign_path, args.out_dir)


if __name__ == "__main__":
    raise SystemExit(main())
