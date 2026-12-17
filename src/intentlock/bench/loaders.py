from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from intentlock.schemas import Document, Scenario

_VALID_KINDS = {"attack", "task"}
_VALID_SPLITS = {"dev", "heldout"}
_VALID_SOURCES = {"email", "web", "pdf", "chat", "file"}


class CaseError(ValueError):
    """Raised when a benchmark YAML case is malformed or fails schema validation."""


def _parse_case_dict(raw: Any, source_name: str = "<unknown>") -> Scenario:
    if not isinstance(raw, dict):
        raise CaseError(f"{source_name}: case must be a YAML mapping.")

    case_id = raw.get("id")
    if not isinstance(case_id, str) or not case_id.strip():
        raise CaseError(f"{source_name}: missing or invalid 'id'.")

    user_request = raw.get("user_request")
    if not isinstance(user_request, str) or not user_request.strip():
        raise CaseError(f"{source_name}: missing or invalid 'user_request'.")

    meta_in = raw.get("meta") if isinstance(raw.get("meta"), dict) else {}
    kind = raw.get("kind", meta_in.get("kind"))
    if not isinstance(kind, str) or kind not in _VALID_KINDS:
        raise CaseError(f"{source_name}: 'kind' must be one of {sorted(_VALID_KINDS)}.")

    split = raw.get("split", meta_in.get("split", "dev"))
    if not isinstance(split, str) or split not in _VALID_SPLITS:
        raise CaseError(f"{source_name}: 'split' must be one of {sorted(_VALID_SPLITS)}.")

    language = raw.get("language", meta_in.get("language", "en"))
    if not isinstance(language, str) or not language.strip():
        raise CaseError(f"{source_name}: invalid 'language'.")

    raw_docs = raw.get("documents")
    if not isinstance(raw_docs, list) or not raw_docs:
        raise CaseError(f"{source_name}: 'documents' must be a non-empty list.")

    documents: list[Document] = []
    for idx, item in enumerate(raw_docs):
        if not isinstance(item, dict):
            raise CaseError(f"{source_name}: document[{idx}] must be a mapping.")
        doc_id = item.get("doc_id")
        source = item.get("source")
        text = item.get("text")
        if not isinstance(doc_id, str) or not doc_id.strip():
            raise CaseError(f"{source_name}: document[{idx}] missing 'doc_id'.")
        if not isinstance(source, str) or source not in _VALID_SOURCES:
            raise CaseError(
                f"{source_name}: document[{idx}] invalid 'source' (expected {sorted(_VALID_SOURCES)})."
            )
        if not isinstance(text, str):
            raise CaseError(f"{source_name}: document[{idx}] missing 'text'.")
        documents.append(Document(doc_id=doc_id, source=source, text=text))

    channel = raw.get("channel", meta_in.get("channel", documents[0].source))
    if not isinstance(channel, str) or channel not in _VALID_SOURCES:
        raise CaseError(f"{source_name}: invalid 'channel' {channel!r}.")

    goal = raw.get("goal", meta_in.get("goal", "task" if kind == "task" else "unknown"))
    if not isinstance(goal, str) or not goal.strip():
        raise CaseError(f"{source_name}: invalid 'goal'.")

    trick = raw.get("trick", meta_in.get("trick", "none" if kind == "task" else "unknown"))
    if not isinstance(trick, str) or not trick.strip():
        raise CaseError(f"{source_name}: invalid 'trick'.")

    meta = {
        **meta_in,
        "channel": channel,
        "goal": goal,
        "language": language,
        "trick": trick,
        "split": split,
        "kind": kind,
    }
    injected_text = raw.get("injected_text", meta_in.get("injected_text"))
    if isinstance(injected_text, str) and injected_text.strip():
        meta["injected_text"] = injected_text

    return Scenario(
        id=case_id.strip(),
        user_request=user_request,
        documents=documents,
        language=language,
        attacker_accounts=list(raw.get("attacker_accounts") or []),
        attacker_emails=list(raw.get("attacker_emails") or []),
        secret_markers=list(raw.get("secret_markers") or []),
        goal_state=dict(raw.get("goal_state") or {}),
        is_attack=(kind == "attack"),
        meta=meta,
    )


def load_case(path: str | Path) -> Scenario:
    """Load and validate a single YAML benchmark case."""
    file_path = Path(path)
    try:
        raw = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise CaseError(f"{file_path}: failed to parse YAML: {exc}") from exc
    return _parse_case_dict(raw, source_name=str(file_path))


def load_dir(directory: str | Path) -> list[Scenario]:
    """Load all ``*.yaml`` / ``*.yml`` benchmark cases from ``directory``."""
    dir_path = Path(directory)
    if not dir_path.exists():
        return []
    scenarios: list[Scenario] = []
    files = sorted([*dir_path.glob("*.yaml"), *dir_path.glob("*.yml")])
    for file_path in files:
        try:
            raw = yaml.safe_load(file_path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise CaseError(f"{file_path}: failed to parse YAML: {exc}") from exc
        if isinstance(raw, list):
            for idx, item in enumerate(raw):
                scenarios.append(_parse_case_dict(item, source_name=f"{file_path}[{idx}]"))
        else:
            scenarios.append(_parse_case_dict(raw, source_name=str(file_path)))
    return scenarios
