from stage_config import StageConfig

config = StageConfig(
    system_prompt="TODO: system prompt — Этап 4: Литературная редактура",
    model="qwen2.5:32b",
    options={"temperature": 0.5, "num_ctx": 8192},
    build_user_prompt=lambda volume, chapter: (
        f"TODO: user prompt for literary — volume={volume}, chapter={chapter}"
    ),
)
