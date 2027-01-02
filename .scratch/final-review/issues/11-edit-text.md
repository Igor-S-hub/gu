# Apply all approved decisions to the text

Type: task
Status: open
Blocked by: 10

## Question

Bring `translation/ru` in line with every approved decision: renames, arbiter local edits, footnotes, tail, place-name capitalization. Method: see [Agree the review method](01-agree-review-method.md).

Plan the slices so that two editors never hold the same chapter at once. If the volume exceeds one session, split this ticket by volume before starting. Output: edited text, a list of doubtful places for the user, a leftover check by script.

Approved in [Settle the tail](02-settle-tail.md), still to apply in earlier chapters; exact lines in the section «Переименования для ранних глав» of [02-tail.md](../findings/02-tail.md):

- 血神子仙蛊: «гу Дитя крови» → «гу Дитя бога крови», chapters 469-2246, with the being in 1066 reworded.
- 魂啸 (the combination or the sound): «гу Вопль души» → «Вопль души», chapters 1243, 1257, 1259, 1445, 1463, 1471.
- 上宗: «верховная секта», chapter 956.
- Idiom «драконы и тигры» → «немало скрытых талантов», chapter 2202. The only literal place left; the idiom occurs in 4 chapters ([02-dragons-tigers.md](../findings/02-dragons-tigers.md)).

Approved in the comments of [Decide on the arbiter and footnote findings](06-decide-arbiter-footnotes.md): four general decisions from the footnote review. The author-slip corrections go into one commit of their own, with nothing else in it, so the user can review and revert it.
