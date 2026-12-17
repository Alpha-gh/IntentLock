from __future__ import annotations

import importlib
import os
from types import ModuleType


def get_service() -> ModuleType:
    """Return the stub service when USE_STUB_SERVICE=1, else the live bench service."""
    if os.getenv("USE_STUB_SERVICE", "0") == "1":
        from intentlock.api import stub_service

        return stub_service
    return importlib.import_module("intentlock.bench.service")
