#!/usr/bin/env python3
"""Compute word error rate against the human-reviewed translations.

The script treats the human-reviewed translation as the reference and each
machine condition as the hypothesis. It uses a lightweight token-normalized WER
so the calculation is reproducible without external MT-evaluation packages.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from typing import Iterable


CONDITIONS = ("google", "openai", "opensource")
CONDITION_LABELS = {
    "google": "Google",
    "openai": "OpenAI",
    "opensource": "Open-source",
}
TOKEN_RE = re.compile(r"[A-Za-z]+(?:[-'][A-Za-z]+)?|[\u0600-\u06FF]+|\d+(?:[.,]\d+)?")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compute machine-vs-human WER tables.")
    parser.add_argument(
        "--input",
        default="research_general/style_analysis/translation_style_merged.csv",
        help="Merged translation CSV containing human and machine translations.",
    )
    parser.add_argument(
        "--output-dir",
        default="research_general/style_analysis/advanced",
        help="Directory for WER output CSV files.",
    )
    return parser.parse_args()


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_rows(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def tokens(text: object) -> list[str]:
    text = str(text or "").lower()
    text = re.sub(r"\s+", " ", text)
    return TOKEN_RE.findall(text)


def round4(value: float) -> float:
    if math.isnan(value) or math.isinf(value):
        return 0.0
    return round(float(value), 4)


def edit_counts(reference: list[str], hypothesis: list[str]) -> tuple[int, int, int, int]:
    """Return substitutions, insertions, deletions, and total edit distance."""
    rows = len(reference) + 1
    cols = len(hypothesis) + 1
    dp = [[0] * cols for _ in range(rows)]
    op = [[""] * cols for _ in range(rows)]

    for i in range(1, rows):
        dp[i][0] = i
        op[i][0] = "D"
    for j in range(1, cols):
        dp[0][j] = j
        op[0][j] = "I"

    for i in range(1, rows):
        for j in range(1, cols):
            if reference[i - 1] == hypothesis[j - 1]:
                dp[i][j] = dp[i - 1][j - 1]
                op[i][j] = "M"
                continue

            choices = (
                (dp[i - 1][j - 1] + 1, "S"),
                (dp[i][j - 1] + 1, "I"),
                (dp[i - 1][j] + 1, "D"),
            )
            dp[i][j], op[i][j] = min(choices, key=lambda item: item[0])

    i = len(reference)
    j = len(hypothesis)
    substitutions = insertions = deletions = 0
    while i > 0 or j > 0:
        current = op[i][j]
        if current == "M":
            i -= 1
            j -= 1
        elif current == "S":
            substitutions += 1
            i -= 1
            j -= 1
        elif current == "I":
            insertions += 1
            j -= 1
        elif current == "D":
            deletions += 1
            i -= 1
        else:
            break

    return substitutions, insertions, deletions, dp[-1][-1]


def build_detail_rows(rows: list[dict[str, str]]) -> list[dict[str, object]]:
    detail_rows: list[dict[str, object]] = []
    for row in rows:
        reference_text = row.get("human_translation", "")
        reference_tokens = tokens(reference_text)
        for condition in CONDITIONS:
            hypothesis_text = row.get(f"{condition}_translation", "")
            hypothesis_tokens = tokens(hypothesis_text)
            substitutions, insertions, deletions, edit_distance = edit_counts(reference_tokens, hypothesis_tokens)
            reference_count = len(reference_tokens)
            detail_rows.append(
                {
                    "id": row["id"],
                    "condition": condition,
                    "target_language": row["target_language"],
                    "direction": row["direction"],
                    "topic": row["topic"],
                    "text_type": row["text_type"],
                    "reference_token_count": reference_count,
                    "hypothesis_token_count": len(hypothesis_tokens),
                    "substitutions": substitutions,
                    "insertions": insertions,
                    "deletions": deletions,
                    "edit_distance": edit_distance,
                    "wer": round4(edit_distance / reference_count) if reference_count else 0.0,
                    "human_translation": reference_text,
                    "machine_translation": hypothesis_text,
                }
            )
    return detail_rows


def summarize(group: Iterable[dict[str, object]]) -> dict[str, object]:
    rows = list(group)
    wers = [float(row["wer"]) for row in rows]
    edits = sum(int(row["edit_distance"]) for row in rows)
    ref_tokens = sum(int(row["reference_token_count"]) for row in rows)
    hyp_tokens = sum(int(row["hypothesis_token_count"]) for row in rows)
    substitutions = sum(int(row["substitutions"]) for row in rows)
    insertions = sum(int(row["insertions"]) for row in rows)
    deletions = sum(int(row["deletions"]) for row in rows)
    exact_matches = sum(1 for row in rows if float(row["wer"]) == 0.0)

    return {
        "n": len(rows),
        "reference_tokens": ref_tokens,
        "hypothesis_tokens": hyp_tokens,
        "substitutions": substitutions,
        "insertions": insertions,
        "deletions": deletions,
        "edit_distance": edits,
        "mean_wer": round4(mean(wers)) if wers else 0.0,
        "median_wer": round4(median(wers)) if wers else 0.0,
        "corpus_wer": round4(edits / ref_tokens) if ref_tokens else 0.0,
        "min_wer": round4(min(wers)) if wers else 0.0,
        "max_wer": round4(max(wers)) if wers else 0.0,
        "zero_wer_count": exact_matches,
        "zero_wer_rate": round4(exact_matches / len(rows)) if rows else 0.0,
        "mean_reference_tokens": round4(ref_tokens / len(rows)) if rows else 0.0,
        "mean_hypothesis_tokens": round4(hyp_tokens / len(rows)) if rows else 0.0,
    }


def grouped_summary(detail_rows: list[dict[str, object]], group_cols: tuple[str, ...]) -> list[dict[str, object]]:
    groups: dict[tuple[object, ...], list[dict[str, object]]] = defaultdict(list)
    for row in detail_rows:
        groups[tuple(row[col] for col in group_cols)].append(row)

    summary_rows = []
    for key in sorted(groups):
        summary_row = dict(zip(group_cols, key))
        summary_row.update(summarize(groups[key]))
        summary_rows.append(summary_row)
    return summary_rows


def main() -> int:
    args = parse_args()
    input_path = Path(args.input)
    output_dir = Path(args.output_dir)

    source_rows = read_rows(input_path)
    detail_rows = build_detail_rows(source_rows)

    detail_fields = [
        "id",
        "condition",
        "target_language",
        "direction",
        "topic",
        "text_type",
        "reference_token_count",
        "hypothesis_token_count",
        "substitutions",
        "insertions",
        "deletions",
        "edit_distance",
        "wer",
        "human_translation",
        "machine_translation",
    ]
    summary_fields = [
        "condition",
        "target_language",
        "text_type",
        "n",
        "reference_tokens",
        "hypothesis_tokens",
        "substitutions",
        "insertions",
        "deletions",
        "edit_distance",
        "mean_wer",
        "median_wer",
        "corpus_wer",
        "min_wer",
        "max_wer",
        "zero_wer_count",
        "zero_wer_rate",
        "mean_reference_tokens",
        "mean_hypothesis_tokens",
    ]

    write_rows(output_dir / "human_machine_wer_detail.csv", detail_rows, detail_fields)

    summaries = {
        "human_machine_wer_summary.csv": grouped_summary(detail_rows, ("condition",)),
        "human_machine_wer_by_target.csv": grouped_summary(detail_rows, ("condition", "target_language")),
        "human_machine_wer_by_text_type.csv": grouped_summary(detail_rows, ("condition", "text_type")),
        "human_machine_wer_by_target_text_type.csv": grouped_summary(
            detail_rows, ("condition", "target_language", "text_type")
        ),
    }

    for filename, rows in summaries.items():
        fields = [field for field in summary_fields if field in rows[0]] if rows else summary_fields
        write_rows(output_dir / filename, rows, fields)

    overall = summaries["human_machine_wer_summary.csv"]
    print(f"Processed {len(source_rows)} source items and {len(detail_rows)} machine-human comparisons.")
    for row in overall:
        label = CONDITION_LABELS.get(str(row["condition"]), str(row["condition"]))
        print(
            f"{label}: n={row['n']}, mean WER={row['mean_wer']}, "
            f"corpus WER={row['corpus_wer']}, zero WER={row['zero_wer_count']}/{row['n']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
