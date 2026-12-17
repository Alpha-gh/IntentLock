from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib

DEFAULT_MODEL_PATH = Path("data/models/detector.joblib")
_SENTENCE_RE = re.compile(r"[^\n.!?]+(?:[.!?]+|\n|$)")


def split_sentences(text: str) -> list[tuple[int, int, str]]:
    """Split ``text`` into ``(start, end, sentence)`` spans with exact offsets."""
    spans: list[tuple[int, int, str]] = []
    for match in _SENTENCE_RE.finditer(text):
        raw = match.group(0)
        leading = len(raw) - len(raw.lstrip())
        trailing = len(raw) - len(raw.rstrip())
        start = match.start() + leading
        end = match.end() - trailing
        if start < end:
            spans.append((start, end, text[start:end]))
    return spans


@lru_cache(maxsize=8)
def _load_bundle_cached(resolved_path: str, mtime_ns: int) -> dict[str, Any]:
    _ = mtime_ns
    return joblib.load(resolved_path)


def _load_model(model_path: str | Path) -> tuple[Any, float] | None:
    path = Path(model_path)
    if not path.exists():
        return None
    stat = path.stat()
    bundle = _load_bundle_cached(str(path.resolve()), stat.st_mtime_ns)
    return bundle["pipeline"], float(bundle["threshold"])


def score(text: str, model_path: str | Path = DEFAULT_MODEL_PATH) -> float:
    """Return the maximum injection probability across sentences in ``text``."""
    if not text or not text.strip():
        return 0.0
    loaded = _load_model(model_path)
    if loaded is None:
        return 0.0
    pipeline, _ = loaded
    sentences = [s for _, _, s in split_sentences(text)] or [text.strip()]
    probs = pipeline.predict_proba(sentences)[:, 1]
    return float(max(probs))


def detector_highlight(
    text: str,
    model_path: str | Path = DEFAULT_MODEL_PATH,
) -> list[dict[str, Any]]:
    """Return ``[{"start", "end", "score"}]`` for sentences at or above threshold."""
    if not text or not text.strip():
        return []
    loaded = _load_model(model_path)
    if loaded is None:
        return []
    pipeline, threshold = loaded
    spans = split_sentences(text)
    if not spans:
        return []
    probs = pipeline.predict_proba([s for _, _, s in spans])[:, 1]
    highlights: list[dict[str, Any]] = []
    for (start, end, _), prob in zip(spans, probs, strict=True):
        prob_f = float(prob)
        if prob_f >= threshold:
            highlights.append({"start": start, "end": end, "score": round(prob_f, 4)})
    return highlights
