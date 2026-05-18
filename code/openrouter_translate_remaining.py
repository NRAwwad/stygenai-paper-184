#!/usr/bin/env python3
"""Translate only unfinished open-source rows through OpenRouter.

This helper is meant for the case where a local Ollama run is partially done
and the remaining study items should be finished through OpenRouter's API.
It preserves the original study CSV and writes a separate output file.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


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

DEFAULT_MODEL = "qwen/qwen3-8b"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


@dataclass
class TranslationRow:
    item_id: str
    source_language: str
    target_language: str
    source_text: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Translate only rows missing from an existing open-source translation CSV."
    )
    parser.add_argument("--input", default="study_set_250.csv", help="Input study CSV path.")
    parser.add_argument(
        "--existing",
        default="translations_ollama.csv",
        help="Existing partial translation CSV used to detect already completed rows.",
    )
    parser.add_argument(
        "--output",
        default="translations_openrouter_qwen_remaining.csv",
        help="Output CSV for only the remaining OpenRouter translations.",
    )
    parser.add_argument(
        "--combined-output",
        default=None,
        help="Optional CSV path for existing completed rows plus new OpenRouter rows.",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="OpenRouter model id.")
    parser.add_argument("--source-column", default="source_text", help="Column containing source text.")
    parser.add_argument("--language-column", default="language", help="Column containing source language code.")
    parser.add_argument("--id-column", default="id", help="Column containing item id.")
    parser.add_argument("--resume", action="store_true", help="Skip rows already present as ok in --output.")
    parser.add_argument("--limit", type=int, default=None, help="Maximum number of new rows to translate.")
    parser.add_argument("--max-retries", type=int, default=3, help="Maximum attempts per row.")
    parser.add_argument("--retry-sleep", type=float, default=2.0, help="Base seconds to sleep between retries.")
    return parser.parse_args()


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def normalize_language(value: object) -> str:
    return str(value or "").strip().lower()


def infer_target_language(source_language: str) -> Optional[str]:
    return TARGET_LANGUAGE_BY_SOURCE.get(source_language)


def target_language_name(language_code: str) -> str:
    return TARGET_LANGUAGE_NAMES.get(language_code, language_code)


def build_prompt(source_text: str, target_language: str) -> str:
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
    raw_rows = read_csv_rows(input_path)
    if not raw_rows:
        raise ValueError("input CSV has no data rows")

    columns = set(raw_rows[0].keys())
    missing = [column for column in (id_column, language_column, source_column) if column not in columns]
    if missing:
        raise ValueError(f"Input file is missing required column(s): {', '.join(missing)}")

    target_column = "target_language" if "target_language" in columns else None
    rows: list[TranslationRow] = []
    for raw in raw_rows:
        source_language = normalize_language(raw.get(language_column))
        target_language = normalize_language(raw.get(target_column)) if target_column else ""
        if not target_language:
            target_language = infer_target_language(source_language) or ""

        rows.append(
            TranslationRow(
                item_id=str(raw.get(id_column, "")).strip(),
                source_language=source_language,
                target_language=target_language,
                source_text=str(raw.get(source_column, "")).strip(),
            )
        )
    return rows


def completed_ids(path: Path) -> set[str]:
    if not path.exists() or path.stat().st_size == 0:
        return set()

    rows = read_csv_rows(path)
    done: set[str] = set()
    for row in rows:
        if (
            str(row.get("status", "")).strip().lower() == "ok"
            and str(row.get("translated_text", "")).strip()
            and str(row.get("id", "")).strip()
        ):
            done.add(str(row["id"]).strip())
    return done


def completed_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists() or path.stat().st_size == 0:
        return []

    rows = []
    for row in read_csv_rows(path):
        if str(row.get("status", "")).strip().lower() == "ok" and str(row.get("translated_text", "")).strip():
            rows.append(normalize_output_row(row))
    return rows


def normalize_output_row(row: dict[str, str]) -> dict[str, str]:
    return {column: str(row.get(column, "") or "") for column in OUTPUT_COLUMNS}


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


def translate_with_openrouter(row: TranslationRow, model: str, api_key: str) -> str:
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("Install requests to use OpenRouter translation.") from exc

    response = requests.post(
        OPENROUTER_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/",
            "X-Title": "Translation Style Study",
        },
        json={
            "model": model,
            "messages": [{"role": "user", "content": build_prompt(row.source_text, row.target_language)}],
            "temperature": 0,
        },
        timeout=180,
    )
    response.raise_for_status()
    data = response.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("OpenRouter returned no choices.")
    translated = str(choices[0].get("message", {}).get("content", "")).strip()
    if not translated:
        raise RuntimeError("OpenRouter returned an empty translation.")
    return translated


def translate_with_retries(
    row: TranslationRow,
    model: str,
    api_key: str,
    max_retries: int,
    retry_sleep: float,
) -> tuple[str, str, str]:
    row_error = validate_row(row)
    if row_error:
        return "", "skipped", row_error

    last_error = ""
    for attempt in range(1, max_retries + 1):
        try:
            return translate_with_openrouter(row, model, api_key), "ok", ""
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < max_retries:
                sleep_for = retry_sleep * attempt
                print(
                    f"[openrouter] retry {attempt}/{max_retries - 1} for id={row.item_id}: {last_error}",
                    flush=True,
                )
                time.sleep(sleep_for)
    return "", "error", last_error


def open_output_writer(output_path: Path, resume: bool) -> tuple[object, csv.DictWriter]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    append = resume and output_path.exists() and output_path.stat().st_size > 0
    handle = output_path.open("a" if append else "w", encoding="utf-8-sig", newline="")
    writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
    if not append:
        writer.writeheader()
        handle.flush()
    return handle, writer


def write_result(
    writer: csv.DictWriter,
    row: TranslationRow,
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
            "provider": "openrouter",
            "model": model,
            "source_text": row.source_text,
            "translated_text": translated_text,
            "status": status,
            "error_message": error_message,
        }
    )


def write_combined_output(existing_path: Path, remaining_path: Path, combined_path: Path) -> None:
    by_id: dict[str, dict[str, str]] = {}
    for row in completed_rows(existing_path):
        by_id[str(row.get("id", "")).strip()] = row
    for row in completed_rows(remaining_path):
        by_id[str(row.get("id", "")).strip()] = row

    combined_path.parent.mkdir(parents=True, exist_ok=True)
    with combined_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for row in by_id.values():
            writer.writerow(normalize_output_row(row))


def main() -> int:
    args = parse_args()
    input_path = Path(args.input)
    existing_path = Path(args.existing)
    output_path = Path(args.output)
    api_key = os.getenv("OPENROUTER_API_KEY")

    if not api_key:
        print("Set OPENROUTER_API_KEY before running this script.", file=sys.stderr)
        return 1

    try:
        rows = read_input_rows(input_path, args.id_column, args.language_column, args.source_column)
    except Exception as exc:
        print(f"Could not read input file: {exc}", file=sys.stderr)
        return 1

    existing_done = completed_ids(existing_path)
    output_done = completed_ids(output_path) if args.resume else set()
    rows_to_translate = [row for row in rows if row.item_id not in existing_done and row.item_id not in output_done]
    if args.limit is not None:
        rows_to_translate = rows_to_translate[: args.limit]

    print(f"Input rows: {len(rows)}", flush=True)
    print(f"Already complete in {existing_path}: {len(existing_done)}", flush=True)
    print(f"Already complete in {output_path}: {len(output_done)}", flush=True)
    print(f"Rows to translate now: {len(rows_to_translate)}", flush=True)

    processed = 0
    handle, writer = open_output_writer(output_path, args.resume)
    with handle:
        for index, row in enumerate(rows_to_translate, start=1):
            print(
                f"[openrouter] {index}/{len(rows_to_translate)} | id={row.item_id} "
                f"| {row.source_language}->{row.target_language}",
                flush=True,
            )
            translated_text, status, error_message = translate_with_retries(
                row=row,
                model=args.model,
                api_key=api_key,
                max_retries=args.max_retries,
                retry_sleep=args.retry_sleep,
            )
            write_result(writer, row, args.model, translated_text, status, error_message)
            handle.flush()
            processed += 1

    if args.combined_output:
        write_combined_output(existing_path, output_path, Path(args.combined_output))
        print(f"Wrote combined open-source output to {args.combined_output}.", flush=True)

    print(f"Done. Processed {processed} row(s), wrote remaining translations to {output_path}.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
