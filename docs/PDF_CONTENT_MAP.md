# PDF Content Map

This file maps the main paper components in `paper/rebutal_stygenai.pdf` to the companion files in this package.

| PDF component | Package files |
|---|---|
| Submitted paper | `paper/rebutal_stygenai.pdf`, `paper/rebutal_stygenai_extracted_text.txt` |
| Overleaf/EAMT materials available locally | `paper/overleaf_source/eamt26.tex`, `paper/overleaf_source/eamt26.bib`, `paper/overleaf_source/eamt26.sty`, `paper/overleaf_source/eamt26.bst` |
| Dataset design, 250 source texts | `data/study_set_250.csv`, `collection_archive/selection_report.md` |
| Candidate collection and curation | `collection_archive/candidates.csv`, `collection_archive/excluded_rows.csv`, `code/news_corpus_collector.py`, `code/curate_study_set.py` |
| Four translation conditions | `outputs/manual_translations_final.csv`, `outputs/translations_google.csv`, `outputs/translations_openai.csv`, `outputs/translations_opensource_combined.csv` |
| Master aligned comparison table | `analysis/translation_style_merged.csv` |
| Table 1 main style metrics | `analysis/style_summary_by_condition.csv` |
| Table 2 machine-human deltas | `analysis/pairwise_deltas_vs_human.csv`, `analysis/advanced/advanced_paired_tests_vs_human.csv` |
| Table 3 paragraph behaviour | `analysis/advanced/paragraph_style_summary.csv` |
| Table 4 surface similarity audit | `analysis/advanced/human_machine_overlap_summary.csv`, `analysis/advanced/human_machine_overlap_overall.csv`, `analysis/advanced/human_machine_overlap_audit.csv`, `paper/overleaf_snippets/corrected_overlap_table.tex` |
| Added WER metric for paper revision | `analysis/advanced/human_machine_wer_summary.csv`, `analysis/advanced/human_machine_wer_detail.csv`, `paper/overleaf_snippets/wer_table.tex`, `paper/overleaf_snippets/wer_paragraph.tex` |
| Qualitative examples | `analysis/qualitative_review_examples.csv`, `analysis/advanced/extreme_style_examples.csv` |
| Generated figures | `analysis/advanced/figures/*.svg` |
| Reproduction scripts | `code/style_analysis.py`, `code/rich_style_analysis.py`, `code/wer_analysis.py` |
