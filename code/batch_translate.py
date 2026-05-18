#!/usr/bin/env python3
"""Batch translation runner for the 250-item translation-style study set."""

from __future__ import annotations

import argparse
import csv
import html
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import pandas as pd
import requests


OUTPUT_COLUMNS = [
    "id",
    "source_language",
    "target_language",
    "provider",
    "model",
    "source_text",
    "translated_text",
    "status",
    "error_message",
]

TARGET_LANGUAGE_BY_SOURCE = {
    "ar": "en",
    "en": "ar",
}

TARGET_LANGUAGE_NAMES = {
    "ar": "Arabic",
    "en": "English",
}

DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_OLLAMA_MODEL = "qwen3:8b"
DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_GOOGLE_PROJECT_ID = ""
DEFAULT_GOOGLE_LOCATION = "global"


@dataclass
class TranslationRow:
    item_id: str
    source_language: str
    target_language: str
    source_text: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Batch translate a study CSV with Google, OpenAI, or Ollama.")
    parser.add_argument("--input", required=True, help="Input study CSV path.")
    parser.add_argument("--provider", required=True, choices=["google", "openai", "ollama"], help="Translation provider.")
    parser.add_argument("--model", default=None, help="Model name for OpenAI or Ollama. Ignored by Google.")
    parser.add_argument("--output", required=True, help="Output translations CSV path.")
    parser.add_argument("--source-column", default="source_text", help="Column containing source text.")
    parser.add_argument("--language-column", default="language", help="Column containing source language code.")
    parser.add_argument("--id-column", default="id", help="Column containing item id.")
    parser.add_argument("--resume", action="store_true", help="Append to output and skip completed rows already present.")
    parser.add_argument("--limit", type=int, default=None, help="Maximum number of new input rows to process.")
    parser.add_argument("--max-retries", type=int, default=3, help="Maximum attempts per row.")
    parser.add_argument("--retry-sleep", type=float, default=2.0, help="Base seconds to sleep between retries.")
    return parser.parse_args()


def normalize_language(value: object) -> str:
    return str(value).strip().lower()


def infer_target_language(source_language: str) -> Optional[str]:
    return TARGET_LANGUAGE_BY_SOURCE.get(source_language)


def target_language_name(language_code: str) -> str:
    return TARGET_LANGUAGE_NAMES.get(language_code, language_code)


def build_model_prompt(source_text: str, target_language: str) -> str:
    target_name = target_language_name(target_language)
    return f"""Translate the following news text into {target_name}.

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
{source_text}"""


def read_input_rows(
    input_path: Path,
    id_column: str,
    language_column: str,
    source_column: str,
) -> list[TranslationRow]:
    df = pd.read_csv(input_path, encoding="utf-8-sig")
    missing = [column for column in (id_column, language_column, source_column) if column not in df.columns]
    if missing:
        raise ValueError(f"Input file is missing required column(s): {', '.join(missing)}")

    target_column = "target_language" if "target_language" in df.columns else None
    rows: list[TranslationRow] = []
    for _, row in df.iterrows():
        item_id = str(row[id_column]).strip()
        source_language = normalize_language(row[language_column])
        source_text = "" if pd.isna(row[source_column]) else str(row[source_column]).strip()
        target_language = normalize_language(row[target_column]) if target_column else infer_target_language(source_language)
        target_language = target_language or ""
        rows.append(
            TranslationRow(
                item_id=item_id,
                source_language=source_language,
                target_language=target_language,
                source_text=source_text,
            )
        )
    return rows


def completed_ids(output_path: Path, provider: str, model: str) -> set[str]:
    if not output_path.exists():
        return set()
    try:
        df = pd.read_csv(output_path, encoding="utf-8-sig")
    except pd.errors.EmptyDataError:
        return set()
    required = {"id", "provider", "model", "translated_text", "status"}
    if not required.issubset(df.columns):
        return set()
    done = df[
        (df["provider"].astype(str) == provider)
        & (df["model"].astype(str) == model)
        & (df["status"].astype(str) == "ok")
        & df["translated_text"].fillna("").astype(str).str.strip().ne("")
    ]
    return set(done["id"].astype(str))


def open_output_writer(output_path: Path, resume: bool) -> tuple[object, csv.DictWriter]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    append = resume and output_path.exists() and output_path.stat().st_size > 0
    handle = output_path.open("a" if append else "w", encoding="utf-8-sig", newline="")
    writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
    if not append:
        writer.writeheader()
        handle.flush()
    return handle, writer


def translate_with_google(row: TranslationRow, model: str) -> str:
    api_key = os.getenv("GOOGLE_API_KEY")
    if api_key:
        response = requests.post(
            "https://translation.googleapis.com/language/translate/v2",
            params={"key": api_key},
            json={
                "q": row.source_text,
                "source": row.source_language,
                "target": row.target_language,
                "format": "text",
            },
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()
        translations = data.get("data", {}).get("translations", [])
        if not translations:
            raise RuntimeError("Google returned no translation.")
        return html.unescape(str(translations[0].get("translatedText", ""))).strip()

    try:
        from google.cloud import translate_v3 as translate
    except ImportError as exc:
        raise RuntimeError("Install google-cloud-translate to use --provider google.") from exc

    project_id = os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("GCLOUD_PROJECT") or DEFAULT_GOOGLE_PROJECT_ID
    if not project_id:
        raise RuntimeError("Set GOOGLE_CLOUD_PROJECT for Google Cloud Translation v3.")

    location = os.getenv("GOOGLE_CLOUD_LOCATION", DEFAULT_GOOGLE_LOCATION)
    parent = f"projects/{project_id}/locations/{location}"
    client = translate.TranslationServiceClient()
    response = client.translate_text(
        request={
            "parent": parent,
            "contents": [row.source_text],
            "mime_type": "text/plain",
            "source_language_code": row.source_language,
            "target_language_code": row.target_language,
        }
    )
    if not response.translations:
        raise RuntimeError("Google returned no translation.")
    return response.translations[0].translated_text.strip()


def translate_with_openai(row: TranslationRow, model: str) -> str:
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("Install openai to use --provider openai.") from exc

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Set OPENAI_API_KEY for OpenAI translation.")

    client = OpenAI(api_key=api_key)
    response = client.responses.create(
        model=model,
        input=build_model_prompt(row.source_text, row.target_language),
        temperature=0,
    )
    translated = getattr(response, "output_text", "") or ""
    if not translated.strip():
        raise RuntimeError("OpenAI returned an empty translation.")
    return translated.strip()



def translate_with_ollama(row: TranslationRow, model: str) -> str:
    base_url = os.getenv("OLLAMA_HOST", DEFAULT_OLLAMA_URL).rstrip("/")
    response = requests.post(
        f"{base_url}/api/generate",
        json={
            "model": model,
            "prompt": build_model_prompt(row.source_text, row.target_language),
            "stream": False,
            "options": {"temperature": 0},
        },
        timeout=300,
    )
    response.raise_for_status()
    data = response.json()
    translated = str(data.get("response", "")).strip()
    if not translated:
        raise RuntimeError("Ollama returned an empty translation.")
    return translated


def provider_model(provider: str, model: Optional[str]) -> str:
    if provider == "google":
        return model or "google-cloud-translate-v3"
    if provider == "openai":
        return model or DEFAULT_OPENAI_MODEL
    if provider == "ollama":
        return model or DEFAULT_OLLAMA_MODEL
    raise ValueError(f"Unsupported provider: {provider}")


def translator_for(provider: str) -> Callable[[TranslationRow, str], str]:
    if provider == "google":
        return translate_with_google
    if provider == "openai":
        return translate_with_openai
    if provider == "ollama":
        return translate_with_ollama
    raise ValueError(f"Unsupported provider: {provider}")


def validate_row(row: TranslationRow) -> Optional[str]:
    if not row.item_id:
        return "missing id"
    if row.source_language not in TARGET_LANGUAGE_BY_SOURCE:
        return f"unsupported source language: {row.source_language}"
    if row.target_language not in TARGET_LANGUAGE_NAMES:
        return f"unsupported target language: {row.target_language}"
    if not row.source_text:
        return "empty source text"
    return None


def translate_with_retries(
    row: TranslationRow,
    provider: str,
    model: str,
    translate_func: Callable[[TranslationRow, str], str],
    max_retries: int,
    retry_sleep: float,
) -> tuple[str, str, str]:
    row_error = validate_row(row)
    if row_error:
        return "", "skipped", row_error

    last_error = ""
    for attempt in range(1, max_retries + 1):
        try:
            return translate_func(row, model), "ok", ""
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < max_retries:
                sleep_for = retry_sleep * attempt
                print(
                    f"[{provider}] retry {attempt}/{max_retries - 1} for id={row.item_id} after error: {last_error}",
                    flush=True,
                )
                time.sleep(sleep_for)
    return "", "error", last_error


def write_result(
    writer: csv.DictWriter,
    row: TranslationRow,
    provider: str,
    model: str,
    translated_text: str,
    status: str,
    error_message: str,
) -> None:
    writer.writerow(
        {
            "id": row.item_id,
            "source_language": row.source_language,
            "target_language": row.target_language,
            "provider": provider,
            "model": model,
            "source_text": row.source_text,
            "translated_text": translated_text,
            "status": status,
            "error_message": error_message,
        }
    )


def main() -> int:
    args = parse_args()
    input_path = Path(args.input)
    output_path = Path(args.output)
    model = provider_model(args.provider, args.model)

    try:
        rows = read_input_rows(input_path, args.id_column, args.language_column, args.source_column)
    except Exception as exc:
        print(f"Could not read input file: {exc}", file=sys.stderr)
        return 1

    already_done = completed_ids(output_path, args.provider, model) if args.resume else set()
    translate_func = translator_for(args.provider)
    total_rows = len(rows)
    processed = 0
    skipped_resume = 0

    handle, writer = open_output_writer(output_path, args.resume)
    with handle:
        for row_number, row in enumerate(rows, start=1):
            if args.resume and row.item_id in already_done:
                skipped_resume += 1
                continue
            if args.limit is not None and processed >= args.limit:
                break

            print(
                f"[{args.provider}] {processed + 1}"
                f"{'/' + str(args.limit) if args.limit is not None else ''}"
                f" | row {row_number}/{total_rows} | id={row.item_id} | {row.source_language}->{row.target_language}",
                flush=True,
            )
            translated_text, status, error_message = translate_with_retries(
                row=row,
                provider=args.provider,
                model=model,
                translate_func=translate_func,
                max_retries=args.max_retries,
                retry_sleep=args.retry_sleep,
            )
            write_result(writer, row, args.provider, model, translated_text, status, error_message)
            handle.flush()
            processed += 1

    print(
        f"Done. Processed {processed} new row(s), skipped {skipped_resume} completed row(s), "
        f"wrote output to {output_path}.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
