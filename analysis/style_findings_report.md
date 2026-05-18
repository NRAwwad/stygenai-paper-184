# Translation Style Analysis Findings

This report compares the final human, Google, OpenAI, and open-source translation outputs for the 250-item news translation study dataset.

## Metrics Used

- Sentence length: sentence count and average tokens per sentence.
- Paragraph structure: paragraph count and average paragraph length.
- Entropy: Shannon token entropy and normalized entropy.
- Simplification proxies: token length ratio, sentence-length ratio, entropy shifts, and lexical richness shifts.
- Repetition: repeated token, bigram, trigram, and duplicate-sentence rates.
- Lexical richness: type-token ratio, root type-token ratio, MATTR-50, and hapax rate.

## Summary By Target Language And Condition

| target_language | condition | n_items | token_count_mean | mean_sentence_length_mean | paragraph_count_mean | token_entropy_mean | mattr_50_mean | repeated_bigram_rate_mean | token_ratio_to_source_mean |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ar | google | 125 | 22.712 | 19.828 | 1.0 | 4.2495 | 0.9591 | 0.0032 | 0.9652 |
| ar | human | 125 | 22.16 | 19.416 | 1.0 | 4.2087 | 0.9583 | 0.0024 | 0.9355 |
| ar | openai | 125 | 22.088 | 19.26 | 1.016 | 4.1998 | 0.9563 | 0.0029 | 0.9329 |
| ar | opensource | 125 | 21.8 | 19.136 | 1.0 | 4.1763 | 0.9561 | 0.0023 | 0.917 |
| en | google | 125 | 29.288 | 25.1727 | 1.0 | 4.4141 | 0.883 | 0.0131 | 1.2563 |
| en | human | 125 | 29.688 | 25.0793 | 1.0 | 4.4297 | 0.8833 | 0.0105 | 1.2716 |
| en | openai | 125 | 29.976 | 25.1713 | 1.0 | 4.4248 | 0.8744 | 0.0127 | 1.2822 |
| en | opensource | 125 | 29.432 | 24.4736 | 1.0 | 4.4266 | 0.879 | 0.0107 | 1.2727 |

## Machine Conditions Compared With Human Translation

| target_language | condition | n_items | token_count_ratio_vs_human_mean | mean_sentence_length_ratio_vs_human_mean | token_entropy_delta_vs_human_mean | mattr_50_delta_vs_human_mean | repeated_bigram_rate_delta_vs_human_mean |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ar | google | 125 | 1.0333 | 1.0264 | 0.0407 | 0.0007 | 0.0009 |
| ar | openai | 125 | 0.9978 | 0.9931 | -0.009 | -0.002 | 0.0005 |
| ar | opensource | 125 | 0.9866 | 0.9914 | -0.0324 | -0.0022 | -0.0001 |
| en | google | 125 | 0.991 | 1.011 | -0.0156 | -0.0003 | 0.0026 |
| en | openai | 125 | 1.0122 | 1.0063 | -0.0049 | -0.0089 | 0.0022 |
| en | opensource | 125 | 1.0058 | 0.991 | -0.0032 | -0.0043 | 0.0002 |

## Automated Highlights

- For target `ar`, highest sentence length: `google` (19.828), lowest: `opensource` (19.136).
- For target `ar`, highest entropy: `google` (4.2495), lowest: `opensource` (4.1763).
- For target `ar`, highest lexical richness: `google` (0.9591), lowest: `opensource` (0.9561).
- For target `ar`, highest bigram repetition: `google` (0.0032), lowest: `opensource` (0.0023).
- For target `ar`, highest length ratio to source: `google` (0.9652), lowest: `opensource` (0.917).
- For target `en`, highest sentence length: `google` (25.1727), lowest: `opensource` (24.4736).
- For target `en`, highest entropy: `human` (4.4297), lowest: `google` (4.4141).
- For target `en`, highest lexical richness: `human` (0.8833), lowest: `openai` (0.8744).
- For target `en`, highest bigram repetition: `google` (0.0131), lowest: `human` (0.0105).
- For target `en`, highest length ratio to source: `openai` (1.2822), lowest: `google` (1.2563).

## Qualitative Review

A qualitative review table with 40 rows was written to `qualitative_review_examples.csv`. It contains examples selected because they show large compression/expansion, entropy shifts, repetition shifts, or sentence-length shifts relative to the human translation.

Suggested qualitative procedure:

1. Review examples by direction (`ar_to_en` and `en_to_ar`).
2. Compare each machine output against the human translation and the source text.
3. Mark whether the metric difference reflects useful concision, oversimplification, redundancy, or unnatural style.
4. Use the quantitative tables to support broad trends, and the example table for close reading.

## Caution

Token-based metrics are useful for systematic comparison, but Arabic and English tokenization are not perfectly comparable. The most reliable comparisons are within the same target language and especially machine outputs compared with the human translation for the same item.
