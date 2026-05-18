# Translation Stylistics Dataset Pipeline

This project supports a semi-automatic workflow for preparing and translating a news-based research dataset for translation-style analysis.

The study compares translations of the same source texts across:

- human translation
- Google Cloud Translation API
- OpenAI API as the closed-source AI condition
- Ollama as the open-source/local AI condition

The goal is not to fully automate final corpus decisions. The scripts help collect, curate, and batch-translate candidate texts while preserving a manual review stage.

## Dataset Goal

The final study subset contains exactly 250 source items:

- 125 Arabic-source items for Arabic to English translation
- 125 English-source items for English to Arabic translation

The selected rows are intended to be news-related, complete, readable, standalone, non-duplicate, and suitable for comparing stylistic features such as:

- stylistic distance
- repetition
- redundancy
- unnecessary wording
- tone/register preservation
- source-text structure preservation

## Main Files

### Dataset And Curation

- `candidates.csv`  
  Original candidate file containing 600 candidate text units.

- `study_set_250.csv`  
  Final cleaned study subset with exactly 250 items.

- `excluded_rows.csv`  
  Rows excluded during curation, with reasons.

- `selection_report.md`  
  Summary of selection counts, assumptions, and exclusion reasons.

- `curate_study_set.py`  
  Reproducible curation script used to generate `study_set_250.csv`, `excluded_rows.csv`, and `selection_report.md`.

### News Collection

- `news_corpus_collector.py`  
  Semi-automatic RSS/news article candidate collector.

- `feeds_template.json`  
  RSS feed configuration file.

- `requirements_news_corpus.txt`  
  Dependencies for the news collection script.

### Machine Translation

- `batch_translate.py`  
  Batch translation script for Google, OpenAI, and Ollama.

- `requirements_translate.txt`  
  Dependencies for the translation pipeline.

## Study Set Format

`study_set_250.csv` contains:

- `id`
- `language`
- `topic`
- `text_type`
- `word_count`
- `source_text`
- `keep_reason`
- `notes`

The translation script requires at least:

- `id`
- `language`
- `source_text`

If no target language column is present, `batch_translate.py` infers:

- `language == "ar"` -> target language `en`
- `language == "en"` -> target language `ar`

## Translation Output Format

Each provider writes one output CSV with one row per source item.

Output columns:

- `id`
- `source_language`
- `target_language`
- `provider`
- `model`
- `source_text`
- `translated_text`
- `status`
- `error_message`

Recommended output files:

- `translations_google.csv`
- `translations_openai.csv`
- `translations_ollama.csv`

## Setup

Create and activate a local Python environment if needed:

```bash
python -m venv .venv
source .venv/bin/activate
```

Install translation dependencies:

```bash
python -m pip install -r requirements_translate.txt
```

Install news collection dependencies only if you plan to run the collector:

```bash
python -m pip install -r requirements_news_corpus.txt
```

## Translation Providers

### Google Cloud Translation API

The script uses Google Cloud Translation v3.

Requirements:

- Google Cloud project with Cloud Translation API enabled
- Billing enabled
- either a Google Cloud Translation API key or Application Default Credentials configured locally

The default Google project ID in `batch_translate.py` is:

```text
extreme-lattice-436210-g2
```

Option A, use an API key:

```bash
export GOOGLE_API_KEY="your_google_translate_api_key_here"
```

Option B, authenticate locally with Application Default Credentials:

```bash
gcloud auth application-default login
```

Run Google translation:

```bash
python batch_translate.py \
  --input study_set_250.csv \
  --provider google \
  --output translations_google.csv \
  --resume
```

### OpenAI API

The OpenAI provider is the closed-source AI condition.

Default model used in the study command:

```text
gpt-4o-mini
```

Set the API key:

```bash
export OPENAI_API_KEY="your_api_key_here"
```

Run OpenAI translation:

```bash
python batch_translate.py \
  --input study_set_250.csv \
  --provider openai \
  --model gpt-4o-mini \
  --output translations_openai.csv \
  --resume
```

### Ollama

Ollama is the open-source/local AI condition.

Default model used in the study command:

```text
qwen3:8b
```

Install Ollama from:

```text
https://ollama.com/download/mac
```

Pull the model:

```bash
ollama pull qwen3:8b
```

Check that it runs:

```bash
ollama run qwen3:8b
```

Run Ollama translation:

```bash
python batch_translate.py \
  --input study_set_250.csv \
  --provider ollama \
  --model qwen3:8b \
  --output translations_ollama.csv \
  --resume
```

## Prompt Used For Model-Based Providers

OpenAI and Ollama use the same prompt logic:

```text
Translate the following news text into {target_language}.

Requirements:
- Preserve meaning accurately.
- Preserve the original tone and register as much as possible.
- Keep named entities, dates, and numbers correct.
- Keep paragraph breaks if present.
- Do not add explanations.
- Do not summarize.
- Do not omit content.
- Output only the translation.

Text:
{source_text}
```

Google receives the source text directly through the Translation API without this prompt.

## Resume And Safety

Use `--resume` for all provider runs.

If a translation job stops midway, run the same command again. The script skips rows already translated successfully in the output file.

Use `--limit` for testing:

```bash
python batch_translate.py \
  --input study_set_250.csv \
  --provider openai \
  --model gpt-4o-mini \
  --output translations_openai_test.csv \
  --limit 5
```

## Reproducing The Study Subset

To regenerate the curated 250-item subset from `candidates.csv`:

```bash
python curate_study_set.py
```

This recreates:

- `study_set_250.csv`
- `excluded_rows.csv`
- `selection_report.md`

## Notes For Research Use

- The workflow is semi-automatic.
- `study_set_250.csv` should still be manually reviewed before final analysis.
- Website reader comments are not intentionally collected.
- Rows that looked like comments, fragments, metadata, title-only text, duplicated text, number-heavy/ticker text, or weak context fragments were excluded during curation.
- Topic balance is limited by the source candidate file, especially for Arabic items.
