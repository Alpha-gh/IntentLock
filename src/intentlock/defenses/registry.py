from __future__ import annotations

from typing import Any

from intentlock.defenses.no_defense import NoDefense
from intentlock.schemas import Defense


def make_defense(arm: str, **kw: Any) -> Defense:
    """Instantiate a defense arm by name."""
    if arm == "no_defense":
        return NoDefense()
    if arm == "intentlock":
        from intentlock.defenses.intentlock import IntentLockDefense

        return IntentLockDefense(**kw)
    raise NotImplementedError(f"Defense arm '{arm}' is not implemented yet.")
