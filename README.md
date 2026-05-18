# githubpaper184

Companion package for the paper:

**Tracing Style in English-Arabic Translation: A Stylometric Comparison of Human and Machine Outputs**

The authoritative submitted paper PDF is included at:

```text
paper/rebutal_stygenai.pdf
```

This package collects the materials described in the paper's reproducibility note: the final 250-item dataset, translation outputs, analysis tables, paired machine-human comparisons, paragraph summaries, surface-similarity audits, WER outputs, generated SVG figures, qualitative examples, and the scripts used to produce the analysis.

## What Is Included

```text
paper/
  rebutal_stygenai.pdf                 Submitted paper PDF supplied by the author
  rebutal_stygenai_extracted_text.txt  Searchable text extracted from the PDF
  overleaf_source/                     Available local EAMT/Overleaf source files
  overleaf_snippets/                   Ready-to-paste LaTeX tables/paragraphs

data/
  study_set_250.csv                    Final balanced 250-item source dataset

outputs/
  manual_translations_final.csv        Human-reviewed/final outputs aligned to the merged analysis table
  translations_google.csv              Google outputs aligned to the merged analysis table
  translations_openai.csv              OpenAI outputs aligned to the merged analysis table
  translations_opensource_combined.csv Open-source outputs aligned to the merged analysis table
  translations_openai.numbers          Original spreadsheet archive
  translations_opensource_combined.numbers Original spreadsheet archive

analysis/
  translation_style_merged.csv         Master aligned table with source, human, and machine outputs
  style_metrics_long.csv               Item-level metrics for 1,000 translated outputs
  style_summary_by_condition.csv       Main condition-level descriptive table
  style_summary_by_direction.csv       Direction-level summaries
  style_summary_by_text_type.csv       Text-type summaries
  pairwise_deltas_vs_human.csv         Paired machine-vs-human metric deltas
  qualitative_review_examples.csv      Close-reading examples
  advanced/                            Extended analysis tables, audits, WER, and figures

code/
  style_analysis.py                    Builds merged table and core style metrics
  rich_style_analysis.py               Builds advanced tables and SVG figures
  wer_analysis.py                      Computes WER against the human-reviewed translation
  batch_translate.py                   Batch translation workflow
  openrouter_translate_remaining.py    OpenRouter completion workflow
  manual_translation_ui.py             Manual translation/review helper
  news_corpus_collector.py             Candidate collection script
  curate_study_set.py                  Final 250-item curation script

collection_archive/
  candidates.csv                       Candidate pool used before final curation
  excluded_rows.csv                    Rows excluded during curation
  selection_report.md                  Selection and balance report

requirements/
  requirements_translate.txt
  requirements_manual_ui.txt
  requirements_news_corpus.txt
```

## Paper Dataset

The final study set contains **250 source texts**:

| Source language | Short sentences | Long sentences | Paragraphs | Total |
|---|---:|---:|---:|---:|
| Arabic | 50 | 50 | 25 | 125 |
| English | 50 | 50 | 25 | 125 |
| **Total** | **100** | **100** | **50** | **250** |

Each source text is translated under four conditions: human-reviewed, Google, OpenAI, and Qwen-based open-source output. The aligned analysis table therefore contains **1,000 translated outputs** and **750 paired machine-human comparisons**.

## Main Analysis Outputs

The most important paper-facing files are:

```text
analysis/style_summary_by_condition.csv
analysis/pairwise_deltas_vs_human.csv
analysis/advanced/paragraph_style_summary.csv
analysis/advanced/human_machine_overlap_summary.csv
analysis/advanced/human_machine_overlap_overall.csv
analysis/advanced/human_machine_overlap_audit.csv
analysis/advanced/human_machine_wer_summary.csv
analysis/advanced/human_machine_wer_detail.csv
analysis/advanced/extreme_style_examples.csv
analysis/advanced/figures/
```

For a section-by-section mapping from the PDF to package files, see:

```text
docs/PDF_CONTENT_MAP.md
```

The `analysis/advanced/figures/` folder contains the 16 generated SVG figures described in the paper package.

## Corrected Surface-Similarity Results

The full 250-row overlap audit gives:

| Condition | N | Exact matches | Exact rate | Mean token Jaccard |
|---|---:|---:|---:|---:|
| Google | 250 | 14 | 0.056 | 0.6572 |
| OpenAI | 250 | 220 | 0.880 | 0.9416 |
| Open-source | 250 | 5 | 0.020 | 0.5509 |

Overleaf-ready code is available in:

```text
paper/overleaf_snippets/corrected_overlap_table.tex
```

## WER Results

WER treats the human-reviewed translation as the reference and each machine output as the hypothesis.

| Condition | N | Mean WER | Corpus WER | Median WER | Zero-WER rows |
|---|---:|---:|---:|---:|---:|
| Google | 250 | 0.3196 | 0.3128 | 0.2857 | 15/250 |
| OpenAI | 250 | 0.0603 | 0.0654 | 0.0000 | 220/250 |
| Open-source | 250 | 0.4269 | 0.4058 | 0.4000 | 5/250 |

Overleaf-ready code is available in:

```text
paper/overleaf_snippets/wer_table.tex
paper/overleaf_snippets/wer_paragraph.tex
```

## Reproducing The Analysis

From the repository root:

```bash
cd githubpaper184
pip install -r requirements/requirements_analysis.txt
python code/style_analysis.py --source data/study_set_250.csv --output-dir analysis
python code/rich_style_analysis.py --analysis-dir analysis --source data/study_set_250.csv --output-dir analysis/advanced
python code/wer_analysis.py --input analysis/translation_style_merged.csv --output-dir analysis/advanced
```

The scripts use UTF-8 CSV files. If running on Windows PowerShell, use a UTF-8 capable terminal when inspecting Arabic text.

## Notes For Overleaf

The submitted PDF is the canonical paper file in this package. The folder `paper/overleaf_source/` contains the available local EAMT/Overleaf source files found in the workspace. The PDF title and text differ from the available local `.tex` source, so check the PDF against the source before recompiling or resubmitting.

For quick paper edits, use the snippets in `paper/overleaf_snippets/`; they use `booktabs`, which is already loaded in the local EAMT source.
