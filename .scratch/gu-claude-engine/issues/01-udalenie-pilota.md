# 01: Remove the pilot comparison tooling

**What to build:** the `pilot-pack` and `pilot-merge` commands, the pilot comparison module and its tests are gone; nothing in the translation pipeline depended on them. The зонд (probe run in the runner) stays. See spec: Pilot removal.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The two subcommands no longer exist in the CLI; `--help` does not list them.
- [ ] The pilot module and its tests are deleted; no other module imports it.
- [ ] The зонд and its tests are untouched and pass.
- [ ] The rest of the suite passes (the live Codex `prompt-input` tests already fail on this machine before any change; see spec, Testing Decisions).
