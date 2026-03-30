from stage_config import StageConfig

config = StageConfig(
    system_prompt="TODO: system prompt — Этап 2: Авторедактура черновика",
    model="qwen2.5:32b",
    options={"temperature": 0.3, "num_ctx": 8192},
    build_user_prompt=lambda volume, chapter: (
        f"TODO: user prompt for edit — volume={volume}, chapter={chapter}"
    ),
)
