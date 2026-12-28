# demo / test: faithfulness of 180 answers

Measured 2026-12-27T22:16:29+05:30.

| Judge | faithfulness | fully faithful answers | scored | without claims |
|---|---|---|---|---|
| lexical | 0.781 | 0.494 | 180 | 0 |
| nli | 0.611 | 0.244 | 180 | 0 |

How well each judge agrees with the labels. Precision and recall are about finding unsupported claims.

| Judge | claims | accuracy | precision | recall | right on 'correct' | right on 'invented' | right on 'wrong' |
|---|---|---|---|---|---|---|---|
| lexical | 420 | 0.874 | 0.832 | 0.700 | 0.943 | 1.000 | 0.400 |
| nli | 420 | 0.886 | 0.717 | 0.992 | 0.843 | 1.000 | 0.983 |

| Judge | unsupported, caught | unsupported, missed | correct, wrongly flagged | correct, accepted |
|---|---|---|---|---|
| lexical | 84 | 36 | 17 | 283 |
| nli | 119 | 1 | 47 | 253 |
