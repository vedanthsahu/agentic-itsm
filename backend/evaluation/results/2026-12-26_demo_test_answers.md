# demo / test: faithfulness of 90 answers

Measured 2026-12-26T18:41:56+05:30.

| Judge | faithfulness | fully faithful answers | scored | without claims |
|---|---|---|---|---|
| lexical | 0.787 | 0.489 | 90 | 0 |
| nli | 0.607 | 0.244 | 90 | 0 |

How well each judge agrees with the labels. Precision and recall are about finding unsupported claims.

| Judge | claims | accuracy | precision | recall | right on 'correct' | right on 'invented' | right on 'wrong' |
|---|---|---|---|---|---|---|---|
| lexical | 210 | 0.890 | 0.878 | 0.717 | 0.960 | 1.000 | 0.433 |
| nli | 210 | 0.876 | 0.702 | 0.983 | 0.833 | 1.000 | 0.967 |
