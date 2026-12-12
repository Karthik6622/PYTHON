"""Tests never talk to the real private repository, whatever secrets are on this machine."""

import pytest

from src import cloud_sync, voice
from src.cloud_store import CloudSettings


@pytest.fixture(autouse=True)
def _no_cloud(monkeypatch):
    monkeypatch.setattr(cloud_sync, "settings", lambda: CloudSettings())
    monkeypatch.setattr(cloud_sync, "_instance", None)
    voice._CACHE.clear()