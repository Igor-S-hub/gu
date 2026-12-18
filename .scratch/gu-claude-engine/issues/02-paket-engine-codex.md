# 02: Engine package with a private Codex module (prefactor)

**What to build:** one `engine` package that is the single access point to agents. All Codex specifics (argv, `--json` event parsing, `app-server` limit reading, failure classification) live in a private Codex module; shared types, the `usage.jsonl` record, timeouts and dry-run printing live in the package. An invocation carries its движок and its role file path. Codex calls are byte-for-byte unchanged. See spec: Package layout, Shared API, Codex module.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Nothing outside the package imports a private module; runner, arbiter and the other callers use only the shared API.
- [ ] The runner never branches on движок; dispatch happens inside the package.
- [ ] A golden test asserts that the argv built for every step equals the pre-refactor argv.
- [ ] Codex event parsing, limit parsing and failure classification tests are moved to the Codex module's own tests (faked `subprocess`).
- [ ] The shared part is tested with a mocked private module (dispatch, `usage.jsonl` record).
- [ ] The live `codex debug prompt-input` tests are disabled with a skip marker, not deleted.
- [ ] Runner/arbiter tests mock the engine package as one access point; the suite passes.
