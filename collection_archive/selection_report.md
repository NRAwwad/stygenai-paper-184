# Selection Report

- Input file: `candidates.csv`
- Total rows reviewed: 600
- Total excluded or not selected: 350
- Final selected rows: 250

## Final Counts By Language

| language | count |
| --- | --- |
| ar | 125 |
| en | 125 |

## Final Counts By Text Type

| language | text_type | count |
| --- | --- | --- |
| ar | long_sentence | 50 |
| ar | paragraph | 25 |
| ar | short_sentence | 50 |
| en | long_sentence | 50 |
| en | paragraph | 25 |
| en | short_sentence | 50 |

## Major Exclusion Reasons

| exclusion_reason | count |
| --- | --- |
| usable but not selected after balancing target counts | 231 |
| dangling quote fragment | 70 |
| too dependent on missing surrounding context | 24 |
| headline-like or title-contaminated row | 13 |
| mostly numbers, dates, prices, or ticker-style information | 10 |
| headline-like or title-only row | 1 |
| duplicate or near-duplicate within language | 1 |

## Assumptions About Columns

- Used `candidate_id` as the original row id.
- Used `source_language` as the source language.
- Used `candidate_type` as the source text type, mapping `short_paragraph` to `paragraph` in the final study file.
- Used `topic` directly where available.
- Used `text` as the source text.
- Used `word_count`, `sentence_count`, `detected_language`, and `quality_flags` for quality checks.

## Balance Notes

- The requested 125 Arabic and 125 English rows were selected exactly.
- The requested within-language mix was also selected exactly: 50 short sentences, 50 long sentences, and 25 paragraphs per language.
- Topic balance is limited by the source file. Clean Arabic candidates are overwhelmingly from `politics_public_affairs`, with only a few usable `economy_business` rows.
- Rows with `number_heavy` or `headline_like` flags were excluded to keep the subset focused on standalone news prose for stylistic comparison.
- Rows with paired quotations were allowed only as lower-priority fallbacks when needed for the exact language/type balance.
- Rows that looked like dangling quotation fragments, ticker-style number rows, broken context fragments, navigation/promotional text, duplicates, or near-duplicates were excluded.
- Reader comments were not separately present as a column; source metadata indicates news outlets and article URLs rather than comment threads.
