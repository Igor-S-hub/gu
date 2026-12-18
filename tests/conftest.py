import pytest

from gu_pipeline.engine import rollout


@pytest.fixture(autouse=True)
def no_real_sessions(tmp_path_factory, monkeypatch):
    """Replay never reads the real ~/.codex/sessions in tests."""
    monkeypatch.setattr(rollout, "SESSIONS_DIR", tmp_path_factory.mktemp("no-sessions"))
