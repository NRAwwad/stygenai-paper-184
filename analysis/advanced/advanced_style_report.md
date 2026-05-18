# Advanced Translation Style Analysis

This report extends the basic style analysis with richer descriptive statistics, paired machine-vs-human comparisons, model-distance scores, topic/text-type summaries, qualitative examples, and SVG figures.

## Generated Figures

![fig_01_dataset_balance](figures/fig_01_dataset_balance.svg)

![fig_02_token_count](figures/fig_02_token_count.svg)

![fig_03_mean_sentence_length](figures/fig_03_mean_sentence_length.svg)

![fig_04_token_entropy](figures/fig_04_token_entropy.svg)

![fig_05_mattr_50](figures/fig_05_mattr_50.svg)

![fig_06_repeated_bigram_rate](figures/fig_06_repeated_bigram_rate.svg)

![fig_07_token_ratio_to_source](figures/fig_07_token_ratio_to_source.svg)

![fig_08_delta_heatmap_vs_human](figures/fig_08_delta_heatmap_vs_human.svg)

![fig_09_sentence_length_by_text_type](figures/fig_09_sentence_length_by_text_type.svg)

![fig_10_paragraph_entropy](figures/fig_10_paragraph_entropy.svg)

![fig_11_distance_to_human](figures/fig_11_distance_to_human.svg)

![fig_12_entropy_vs_repetition](figures/fig_12_entropy_vs_repetition.svg)

![fig_13_length_vs_lexical_richness](figures/fig_13_length_vs_lexical_richness.svg)

![fig_14_token_count_distribution](figures/fig_14_token_count_distribution.svg)

![fig_15_entropy_distribution](figures/fig_15_entropy_distribution.svg)

![fig_16_human_machine_overlap](figures/fig_16_human_machine_overlap.svg)

## Quantitative Findings

### Arabic target
- Highest sentence length: `Google` (19.8280); lowest: `Open-source` (19.1360).
- Highest entropy: `Google` (4.2495); lowest: `Open-source` (4.1763).
- Highest lexical richness: `Google` (0.9591); lowest: `Open-source` (0.9561).
- Highest bigram repetition: `Google` (0.0032); lowest: `Open-source` (0.0023).
- Highest source-length ratio: `Google` (0.9652); lowest: `Open-source` (0.9170).
- Closest machine condition to human by combined style distance: `OpenAI` (0.0377; lower is closer).

### English target
- Highest sentence length: `Google` (25.1727); lowest: `Open-source` (24.4736).
- Highest entropy: `Human` (4.4297); lowest: `Google` (4.4141).
- Highest lexical richness: `Human` (0.8833); lowest: `OpenAI` (0.8744).
- Highest bigram repetition: `Google` (0.0131); lowest: `Human` (0.0105).
- Highest source-length ratio: `OpenAI` (1.2822); lowest: `Google` (1.2563).
- Closest machine condition to human by combined style distance: `OpenAI` (0.0638; lower is closer).

### Paragraph Units
- `Arabic target` / `Google` / `mattr_50`: mean delta vs human 0.0076, effect size dz 0.262.
- `Arabic target` / `OpenAI` / `mattr_50`: mean delta vs human 0.0, effect size dz 0.0.
- `Arabic target` / `Open-source` / `mattr_50`: mean delta vs human -0.0047, effect size dz -0.1022.
- `Arabic target` / `Google` / `repeated_bigram_rate`: mean delta vs human -0.002, effect size dz -0.1914.
- `Arabic target` / `OpenAI` / `repeated_bigram_rate`: mean delta vs human 0.0, effect size dz 0.0.
- `Arabic target` / `Open-source` / `repeated_bigram_rate`: mean delta vs human -0.0016, effect size dz -0.1262.
- `Arabic target` / `Google` / `token_count`: mean delta vs human 0.24, effect size dz 0.0906.
- `Arabic target` / `OpenAI` / `token_count`: mean delta vs human 0.0, effect size dz 0.0.
- `Arabic target` / `Open-source` / `token_count`: mean delta vs human -0.24, effect size dz -0.0861.
- `Arabic target` / `Google` / `token_entropy`: mean delta vs human 0.0364, effect size dz 0.3547.
- `Arabic target` / `OpenAI` / `token_entropy`: mean delta vs human 0.0, effect size dz 0.0.
- `Arabic target` / `Open-source` / `token_entropy`: mean delta vs human -0.006, effect size dz -0.0469.
- `English target` / `Google` / `mattr_50`: mean delta vs human 0.0001, effect size dz 0.0031.
- `English target` / `OpenAI` / `mattr_50`: mean delta vs human 0.0, effect size dz 0.0.
- `English target` / `Open-source` / `mattr_50`: mean delta vs human 0.0082, effect size dz 0.2281.
- `English target` / `Google` / `repeated_bigram_rate`: mean delta vs human 0.0028, effect size dz 0.1608.
- `English target` / `OpenAI` / `repeated_bigram_rate`: mean delta vs human 0.0, effect size dz 0.0.
- `English target` / `Open-source` / `repeated_bigram_rate`: mean delta vs human -0.0037, effect size dz -0.1862.
- `English target` / `Google` / `token_count`: mean delta vs human -1.04, effect size dz -0.2538.
- `English target` / `OpenAI` / `token_count`: mean delta vs human 0.0, effect size dz 0.0.
- `English target` / `Open-source` / `token_count`: mean delta vs human -1.92, effect size dz -0.5259.
- `English target` / `Google` / `token_entropy`: mean delta vs human -0.0371, effect size dz -0.3601.
- `English target` / `OpenAI` / `token_entropy`: mean delta vs human 0.0, effect size dz 0.0.
- `English target` / `Open-source` / `token_entropy`: mean delta vs human -0.0188, effect size dz -0.1772.
## Human-Machine Overlap Audit

This audit checks whether final human translations are identical or very similar to machine outputs. This matters because high overlap reduces the interpretability of stylistic-distance comparisons.

| condition | exact matches | n | exact match rate | mean token Jaccard |
| --- | --- | --- | --- | --- |
| Google | 14 | 250 | 0.056 | 0.6572 |
| OpenAI | 220 | 250 | 0.88 | 0.9416 |
| Open-source | 5 | 250 | 0.02 | 0.5509 |

If high overlap is expected because machine drafts were manually reviewed and accepted, document that workflow clearly in the methodology. If the human condition must represent fully independent human translation, any identical rows should be re-reviewed or retranslated.

## Qualitative Analysis

`extreme_style_examples.csv` contains 84 rows for close reading. These rows were selected because they show the strongest compression, expansion, entropy shifts, repetition increases, lexical-richness decreases, or sentence-length changes relative to the human translation.

A useful qualitative coding scheme is:

- `accurate_concision`: shorter but meaning-preserving.
- `oversimplification`: shorter with lost nuance, weaker register, or omitted emphasis.
- `redundancy`: unnecessary wording, repeated phrasing, or inflated sentence structure.
- `literalism`: source-like structure that feels unnatural in the target language.
- `register_shift`: news tone becomes too casual, too formal, or too explanatory.
- `entity_or_number_risk`: named entities, dates, or numbers need checking.

## Method Notes

- Comparisons are safest within the same target language because Arabic and English tokenization differ.
- Machine-vs-human deltas are paired by item ID, so each machine output is compared with the human translation for the same source text.
- Approximate p-values use a normal approximation over paired deltas. Treat them as screening signals, not a substitute for expert qualitative interpretation.
- SVG figures are generated without external plotting libraries, making the analysis reproducible in the current lightweight environment.

## Output Tables

- `advanced_descriptive_stats.csv`
- `advanced_paired_tests_vs_human.csv`
- `model_similarity_scores.csv`
- `topic_style_summary.csv`
- `paragraph_style_summary.csv`
- `feature_correlations_by_condition.csv`
- `model_rankings_by_metric.csv`
- `extreme_style_examples.csv`
- `human_machine_overlap_audit.csv`
- `human_machine_overlap_summary.csv`