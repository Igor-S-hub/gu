"""Pipeline config rules shared by all modules (minimal: effort check)."""

ALLOWED_EFFORTS = ("none", "minimal", "low", "medium")


def check_effort(effort: str) -> str:
    """Reject effort above medium: if quality is poor, change the model, not the effort."""
    if effort not in ALLOWED_EFFORTS:
        raise ValueError(
            f"effort {effort!r} is not allowed (max medium; one of {', '.join(ALLOWED_EFFORTS)})"
        )
    return effort
