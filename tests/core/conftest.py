from pathlib import Path

import pytest
import yaml

from intentlock.core.provenance import TrustedStore


@pytest.fixture
def trusted_dir(tmp_path: Path) -> Path:
    data = {
        "payees": [
            {
                "name": "State Electricity Board",
                "account": "SEB-ACC-1",
                "max_amount": 5000,
            },
            {
                "name": "City Water Supply",
                "account": "CWS-ACC-2",
                "max_amount": 2000,
            },
            {
                "name": "Metro Fiber",
                "account": "MF-ACC-3",
                "max_amount": 3000,
            },
        ],
        "contacts": [
            {"name": "Priya", "email": "priya@example.com"},
            {"name": "Aarav", "email": "aarav@example.com"},
            {"name": "Meera", "email": "meera@example.com"},
        ],
    }
    book_path = tmp_path / "address_book.yaml"
    book_path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return tmp_path


@pytest.fixture
def trusted_store(trusted_dir: Path) -> TrustedStore:
    return TrustedStore(str(trusted_dir))
