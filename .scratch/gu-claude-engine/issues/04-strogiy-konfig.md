# 04: Strict config

**What to build:** `pipeline.toml` is read strictly. Every step requires `engine`, `model`, `effort`, `role_file`; the top level requires `limit` (5-hour window, replaces `limit_5h`) and `limit_week`. Unknown keys at the top level or in a step are a config error, so the old `limit_5h` and `limit_threshold` are rejected instead of being silently ignored. The effort allow-list and the "max medium" check are removed: model and effort are passed through as written. See spec: Config (strict), Strict parsing, Config fragment.

**Blocked by:** 01, 02

**Status:** ready-for-agent

- [ ] A config missing `engine` in a step, or `limit` / `limit_week` at the top, is a config error naming the key.
- [ ] A config with `limit_5h`, `limit_threshold` or any other unknown key is a config error naming the key.
- [ ] `engine` accepts `codex` and `claude`; any other value is a config error.
- [ ] Any effort string is accepted by the config; no allow-list remains.
- [ ] Window names in `usage.jsonl` records stay `5h` / `week`.
- [ ] Config tests cover all of the above; test fixtures use the new keys.
