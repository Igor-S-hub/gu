from stage_config import StageConfig

config = StageConfig(
    system_prompt="TODO: system prompt — Этап 1: Черновой перевод (CN → RU)",
    model="qwen2.5:32b",
    options={"temperature": 0.2, "num_ctx": 8192},
    build_user_prompt=lambda volume, chapter: (
        f"TODO: user prompt for draft — volume={volume}, chapter={chapter}"
    ),
)
