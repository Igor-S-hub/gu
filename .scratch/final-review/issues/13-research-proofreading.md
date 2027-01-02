# Research how to proofread a machine translation of a novel

Type: research
Status: resolved

## Question

What is known to work for proofreading a long LLM translation with LLM agents: reading the Russian alone against comparing with the original, separate passes or one, finding errors apart from fixing them, and keeping an editor from rewriting the author? Back each claim with its source.

Start from the earlier research in this repo, branches `research/recenzenty` and `research/gotovye-resheniya`; look outside only for what they leave open.

## Answer

Findings with sources: [13-proofreading-research.md](../findings/13-proofreading-research.md).

- Compare with the original: omissions and fluent distortions are nearly invisible in the Russian alone. A Russian-only reading can be an addition. Evidence is from human revisers and is mixed; no direct LLM comparison was found.
- Detection is noisy: about 50% precision and recall against human annotation for the best models (en-ru). One round will not find everything.
- Splitting the pass by error type raised recall (51.5 to 54.8) and cut precision more (46.2 to 37.6), so F1 fell. It is worth it only if a separate check filters the findings; the pilot should settle this.
- Different models together find more than the same model run again.
- Keep finding apart from fixing; the editor returns only "old → new" replacements, and a script checks their bounds (inference).
- Slice of 3-5 chapters per agent and planted errors to measure recall in the pilot (inference).
- No source covers literary zh-ru proofreading directly.
