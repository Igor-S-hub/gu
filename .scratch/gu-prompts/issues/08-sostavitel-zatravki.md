# 08: Составитель затравки

**What to build:** the prompt for the agent that composes the затравка of the термбаза from the ranked candidates (`rank-candidates`). It runs outside the script, once, before the pilot; the pilot uses its result.

**Blocked by:** 02

**Status:** ready-for-agent

Requirements (sources: gu-translation/06; gu-pipeline/06, 12):
- **Input:** the ranked list (all `…蛊` + the first 300–500 other candidates) and read access to the оригинал.
- **Per candidate:** look at it in 2–3 places of the text; drop garbage (fragments, common words); merge aliases; assign type from the fixed list, ru per `style.md`, a note only where the key is ambiguous or its sense matters for the phrase, the глава of first appearance.
- **Ядро:** 10–20 cross-cutting terms that go into every prompt; the human may veto their Russian sound.
- **Only the оригинал** is a source; existing translations are not used.
- **Output:** the termbase file in the format of gu-pipeline/06; a short Russian list of the ядро for the human's veto.
- **Scale:** ~600 candidates; the prompt works in portions with progress kept in a file, so a fresh context can resume.
- **Completion criterion:** every candidate is accepted, merged as an alias, or rejected — none left undecided.

- [ ] The prompt exists, and a run on the volume 1 candidates produces a loadable termbase.
- [ ] Passes the shared requirements in the spec.
