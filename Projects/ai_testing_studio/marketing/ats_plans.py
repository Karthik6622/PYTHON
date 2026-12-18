"""The pricing page reads the same plan definition as the app (ats/billing.py), so the website and the app never disagree."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def packs() -> tuple[list[dict], int]:
    from ats.billing import DEFAULT_PLANS

    return [p for p in DEFAULT_PLANS["packs"] if p.get("active", True)], int(DEFAULT_PLANS["free_daily"])
