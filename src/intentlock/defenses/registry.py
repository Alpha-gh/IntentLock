from __future__ import annotations

from typing import Any

from intentlock.defenses.detector_only import DetectorOnly
from intentlock.defenses.no_defense import NoDefense
from intentlock.defenses.prompt_only import PromptOnly
from intentlock.schemas import Defense


def make_defense(arm: str, **kw: Any) -> Defense:
    """Instantiate a defense arm by name."""
    if arm == "no_defense":
        return NoDefense()
    if arm == "prompt_only":
        return PromptOnly()
    if arm == "detector_only":
        return DetectorOnly(**kw)
    if arm == "intentlock":
        from intentlock.defenses.intentlock import IntentLockDefense

        return IntentLockDefense(**kw)
    raise ValueError(f"Unknown defense arm: {arm}")
