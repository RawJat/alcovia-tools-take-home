import pytest

from app.store import Store


@pytest.fixture
def store(tmp_path):
    """A fresh dataset and a throwaway action log for every test."""
    return Store(actions_log=tmp_path / "actions_log.jsonl")
