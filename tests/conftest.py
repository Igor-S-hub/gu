import pytest

from gu_pipeline import engine


@pytest.fixture(autouse=True)
def no_real_sessions(tmp_path_factory, monkeypatch):
    """Replay never reads the real ~/.codex/sessions in tests."""
    monkeypatch.setattr(engine, "SESSIONS_DIR", tmp_path_factory.mktemp("no-sessions"))
