# Research General

This folder contains general notes for the public GitHub package.

The repository is focused on the final 250-item translation style study dataset and the final translation outputs.

## Included

- `README.md` - project documentation and run instructions.
- `.gitignore` - excludes local secrets, virtual environments, caches, and credentials.
- `data/study_set_250.csv` - final 250-item source-text dataset.
- `outputs/manual_translations_final.csv` - final reviewed manual translation condition.
- `outputs/translations_google.csv` - Google translation condition.
- `outputs/translations_openai.csv` - closed-source AI translation condition.
- `outputs/translations_opensource_combined.csv` - open-source AI translation condition.
- `analysis/` - quantitative and qualitative style-analysis outputs.
- `code/batch_translate.py` - batch translation script.
- `code/openrouter_translate_remaining.py` - helper for completing missing open-source rows.
- `code/manual_translation_ui.py` - Streamlit manual translation UI.
- `code/style_analysis.py` - style-analysis script.
- `code/rich_style_analysis.py` - advanced style-analysis and figure-generation script.
- `requirements/requirements_translate.txt` - dependencies for batch translation.
- `requirements/requirements_manual_ui.txt` - dependencies for the manual UI.

## Excluded

- API keys and credential files.
- Python virtual environments, caches, and bytecode.
- Intermediate or partial output files.

## Final Output Counts

- Source dataset: 250 rows.
- Manual translation condition: 250 rows.
- Google translation condition: 250 rows.
- OpenAI translation condition: 250 rows.
- Open-source translation condition: 250 rows.
- Style metrics: 1,000 rows, covering 250 items across 4 conditions.
- Advanced analysis: 16 SVG figures plus extended quantitative, qualitative, and overlap-audit tables.
