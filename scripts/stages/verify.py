from stage_config import StageConfig

config = StageConfig(
    system_prompt="TODO: system prompt — Этап 3: Верификация (оригинал vs перевод)",
    model="qwen2.5:32b",
    options={"temperature": 0.1, "num_ctx": 16384},
    build_user_prompt=lambda volume, chapter: (
        f"TODO: user prompt for verify — volume={volume}, chapter={chapter}"
    ),
)
