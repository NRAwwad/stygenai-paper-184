#!/usr/bin/env python3
"""Quantitative style analysis for the 250-item translation study dataset."""

from __future__ import annotations

import argparse
import csv
import math
import re
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


CONDITIONS = {
    "human": {
        "path": Path("outputs/manual_translations_final.csv"),
        "text_column": "human_translation",
    },
    "google": {
        "path": Path("outputs/translations_google.csv"),
        "text_column": "translated_text",
    },
    "openai": {
        "path": Path("outputs/translations_openai.csv"),
        "text_column": "translated_text",
    },
    "opensource": {
        "path": Path("outputs/translations_opensource_combined.csv"),
        "text_column": "translated_text",
    },
}

SOURCE_PATH = Path("data/study_set_250.csv")
OUTPUT_DIR = Path("analysis")

ARABIC_RE = re.compile(r"[\u0600-\u06FF]+")
TOKEN_RE = re.compile(r"[A-Za-z]+(?:[-'][A-Za-z]+)?|[\u0600-\u06FF]+|\d+(?:[.,]\d+)?")
SENTENCE_END_RE = re.compile(r"(?<=[.!?؟])\s+|\n+")
PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n+")


@dataclass
class TextMetrics:
    char_count: int
    token_count: int
    type_count: int
    sentence_count: int
    paragraph_count: int
    mean_sentence_length: float
    median_sentence_length: float
    mean_paragraph_length: float
    token_entropy: float
    normalized_entropy: float
    type_token_ratio: float
    root_type_token_ratio: float
    mattr_50: float
    hapax_rate: float
    repeated_token_rate: float
    top_token_share: float
    repeated_bigram_rate: float
    repeated_trigram_rate: float
    duplicate_sentence_rate: float


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyse translation-style metrics across study conditions.")
    parser.add_argument("--source", default=str(SOURCE_PATH), help="Path to study_set_250.csv.")
    parser.add_argument("--manual", default=str(CONDITIONS["human"]["path"]), help="Manual translations CSV.")
    parser.add_argument("--google", default=str(CONDITIONS["google"]["path"]), help="Google translations CSV.")
    parser.add_argument("--openai", default=str(CONDITIONS["openai"]["path"]), help="OpenAI translations CSV.")
    parser.add_argument(
        "--opensource",
        default=str(CONDITIONS["opensource"]["path"]),
        help="Open-source translations CSV.",
    )
    parser.add_argument("--output-dir", default=str(OUTPUT_DIR), help="Directory for analysis outputs.")
    return parser.parse_args()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def clean_text(text: str) -> str:
    return re.sub(r"[ \t]+", " ", str(text or "").replace("\r\n", "\n").replace("\r", "\n")).strip()


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_RE.findall(clean_text(text))]


def split_sentences(text: str) -> list[str]:
    cleaned = clean_text(text)
    if not cleaned:
        return []
    parts = [part.strip() for part in SENTENCE_END_RE.split(cleaned) if part.strip()]
    return parts or [cleaned]


def split_paragraphs(text: str) -> list[str]:
    cleaned = clean_text(text)
    if not cleaned:
        return []
    paragraphs = [part.strip() for part in PARAGRAPH_SPLIT_RE.split(cleaned) if part.strip()]
    return paragraphs or [cleaned]


def shannon_entropy(tokens: list[str]) -> float:
    if not tokens:
        return 0.0
    counts = Counter(tokens)
    total = len(tokens)
    return -sum((count / total) * math.log2(count / total) for count in counts.values())


def ngrams(tokens: list[str], n: int) -> list[tuple[str, ...]]:
    return [tuple(tokens[index : index + n]) for index in range(0, max(0, len(tokens) - n + 1))]


def repeated_ngram_rate(tokens: list[str], n: int) -> float:
    grams = ngrams(tokens, n)
    if not grams:
        return 0.0
    counts = Counter(grams)
    repeated = sum(count - 1 for count in counts.values() if count > 1)
    return repeated / len(grams)


def moving_average_ttr(tokens: list[str], window: int = 50) -> float:
    if not tokens:
        return 0.0
    if len(tokens) <= window:
        return len(set(tokens)) / len(tokens)
    scores = []
    for index in range(0, len(tokens) - window + 1):
        window_tokens = tokens[index : index + window]
        scores.append(len(set(window_tokens)) / window)
    return statistics.fmean(scores)


def safe_mean(values: Iterable[float]) -> float:
    values = list(values)
    return statistics.fmean(values) if values else 0.0


def safe_median(values: Iterable[float]) -> float:
    values = list(values)
    return statistics.median(values) if values else 0.0


def round_float(value: float, digits: int = 4) -> float:
    if value is None or isinstance(value, str):
        return value
    if math.isnan(value) or math.isinf(value):
        return 0.0
    return round(float(value), digits)


def text_metrics(text: str) -> TextMetrics:
    cleaned = clean_text(text)
    tokens = tokenize(cleaned)
    types = set(tokens)
    sentences = split_sentences(cleaned)
    paragraphs = split_paragraphs(cleaned)
    sentence_lengths = [len(tokenize(sentence)) for sentence in sentences if tokenize(sentence)]
    paragraph_lengths = [len(tokenize(paragraph)) for paragraph in paragraphs if tokenize(paragraph)]
    counts = Counter(tokens)
    entropy = shannon_entropy(tokens)
    normalized_entropy = entropy / math.log2(len(types)) if len(types) > 1 else 0.0
    repeated_tokens = sum(count - 1 for count in counts.values() if count > 1)
    duplicate_sentences = len(sentences) - len({sentence.lower() for sentence in sentences})

    token_count = len(tokens)
    type_count = len(types)
    return TextMetrics(
        char_count=len(cleaned),
        token_count=token_count,
        type_count=type_count,
        sentence_count=len(sentences),
        paragraph_count=len(paragraphs),
        mean_sentence_length=safe_mean(sentence_lengths),
        median_sentence_length=safe_median(sentence_lengths),
        mean_paragraph_length=safe_mean(paragraph_lengths),
        token_entropy=entropy,
        normalized_entropy=normalized_entropy,
        type_token_ratio=(type_count / token_count) if token_count else 0.0,
        root_type_token_ratio=(type_count / math.sqrt(token_count)) if token_count else 0.0,
        mattr_50=moving_average_ttr(tokens, 50),
        hapax_rate=(sum(1 for count in counts.values() if count == 1) / token_count) if token_count else 0.0,
        repeated_token_rate=(repeated_tokens / token_count) if token_count else 0.0,
        top_token_share=(max(counts.values()) / token_count) if token_count else 0.0,
        repeated_bigram_rate=repeated_ngram_rate(tokens, 2),
        repeated_trigram_rate=repeated_ngram_rate(tokens, 3),
        duplicate_sentence_rate=(duplicate_sentences / len(sentences)) if sentences else 0.0,
    )


def metrics_to_dict(metrics: TextMetrics) -> dict[str, float | int]:
    return {
        "char_count": metrics.char_count,
        "token_count": metrics.token_count,
        "type_count": metrics.type_count,
        "sentence_count": metrics.sentence_count,
        "paragraph_count": metrics.paragraph_count,
        "mean_sentence_length": round_float(metrics.mean_sentence_length),
        "median_sentence_length": round_float(metrics.median_sentence_length),
        "mean_paragraph_length": round_float(metrics.mean_paragraph_length),
        "token_entropy": round_float(metrics.token_entropy),
        "normalized_entropy": round_float(metrics.normalized_entropy),
        "type_token_ratio": round_float(metrics.type_token_ratio),
        "root_type_token_ratio": round_float(metrics.root_type_token_ratio),
        "mattr_50": round_float(metrics.mattr_50),
        "hapax_rate": round_float(metrics.hapax_rate),
        "repeated_token_rate": round_float(metrics.repeated_token_rate),
        "top_token_share": round_float(metrics.top_token_share),
        "repeated_bigram_rate": round_float(metrics.repeated_bigram_rate),
        "repeated_trigram_rate": round_float(metrics.repeated_trigram_rate),
        "duplicate_sentence_rate": round_float(metrics.duplicate_sentence_rate),
    }


def infer_target_language(source_language: str) -> str:
    return "en" if source_language == "ar" else "ar"


def direction(source_language: str) -> str:
    return "ar_to_en" if source_language == "ar" else "en_to_ar"


def condition_rows(path: Path, text_column: str, condition: str) -> dict[str, dict[str, str]]:
    rows = {}
    for row in read_csv(path):
        item_id = str(row.get("id", "")).strip()
        if not item_id:
            continue
        rows[item_id] = {
            "condition": condition,
            "provider": str(row.get("provider", condition) or condition),
            "model": str(row.get("model", condition) or condition),
            "text": str(row.get(text_column, "") or ""),
            "status": str(row.get("status", "") or ""),
        }
    return rows


def build_merged_rows(source_rows: list[dict[str, str]], condition_maps: dict[str, dict[str, dict[str, str]]]) -> list[dict[str, object]]:
    merged = []
    for row in source_rows:
        item_id = str(row.get("id", "")).strip()
        source_language = str(row.get("language", "")).strip()
        out: dict[str, object] = {
            "id": item_id,
            "source_language": source_language,
            "target_language": infer_target_language(source_language),
            "direction": direction(source_language),
            "topic": row.get("topic", ""),
            "text_type": row.get("text_type", ""),
            "source_word_count": row.get("word_count", ""),
            "source_text": row.get("source_text", ""),
        }
        for condition, rows_by_id in condition_maps.items():
            translation = rows_by_id.get(item_id, {})
            out[f"{condition}_translation"] = translation.get("text", "")
            out[f"{condition}_provider"] = translation.get("provider", "")
            out[f"{condition}_model"] = translation.get("model", "")
            out[f"{condition}_status"] = translation.get("status", "")
        merged.append(out)
    return merged


def build_metrics_rows(merged_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    metric_rows: list[dict[str, object]] = []
    for row in merged_rows:
        source_text = str(row["source_text"])
        source_metrics = text_metrics(source_text)
        source_token_count = source_metrics.token_count
        source_mean_sentence_length = source_metrics.mean_sentence_length

        for condition in CONDITIONS:
            text = str(row.get(f"{condition}_translation", ""))
            metrics = text_metrics(text)
            metric_row = {
                "id": row["id"],
                "condition": condition,
                "provider": row.get(f"{condition}_provider", ""),
                "model": row.get(f"{condition}_model", ""),
                "source_language": row["source_language"],
                "target_language": row["target_language"],
                "direction": row["direction"],
                "topic": row["topic"],
                "text_type": row["text_type"],
                "source_token_count": source_token_count,
                "source_mean_sentence_length": round_float(source_mean_sentence_length),
                "source_paragraph_count": source_metrics.paragraph_count,
                "status": row.get(f"{condition}_status", ""),
            }
            metric_row.update(metrics_to_dict(metrics))
            metric_row["token_ratio_to_source"] = round_float(
                metrics.token_count / source_token_count if source_token_count else 0.0
            )
            metric_row["sentence_length_ratio_to_source"] = round_float(
                metrics.mean_sentence_length / source_mean_sentence_length if source_mean_sentence_length else 0.0
            )
            metric_row["paragraph_count_delta_from_source"] = metrics.paragraph_count - source_metrics.paragraph_count
            metric_rows.append(metric_row)
    return metric_rows


def add_manual_deltas(metric_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    manual_by_id = {row["id"]: row for row in metric_rows if row["condition"] == "human"}
    delta_rows = []
    for row in metric_rows:
        manual = manual_by_id.get(row["id"])
        if not manual or row["condition"] == "human":
            continue
        out = {
            "id": row["id"],
            "condition": row["condition"],
            "provider": row["provider"],
            "model": row["model"],
            "source_language": row["source_language"],
            "target_language": row["target_language"],
            "direction": row["direction"],
            "topic": row["topic"],
            "text_type": row["text_type"],
        }
        for metric in [
            "token_count",
            "mean_sentence_length",
            "sentence_count",
            "paragraph_count",
            "token_entropy",
            "normalized_entropy",
            "type_token_ratio",
            "mattr_50",
            "repeated_token_rate",
            "repeated_bigram_rate",
            "repeated_trigram_rate",
        ]:
            value = float(row[metric])
            manual_value = float(manual[metric])
            out[f"{metric}_delta_vs_human"] = round_float(value - manual_value)
            out[f"{metric}_ratio_vs_human"] = round_float(value / manual_value if manual_value else 0.0)
        delta_rows.append(out)
    return delta_rows


def summarize(rows: list[dict[str, object]], group_columns: list[str]) -> list[dict[str, object]]:
    metric_columns = [
        "token_count",
        "sentence_count",
        "paragraph_count",
        "mean_sentence_length",
        "mean_paragraph_length",
        "token_entropy",
        "normalized_entropy",
        "type_token_ratio",
        "mattr_50",
        "hapax_rate",
        "repeated_token_rate",
        "top_token_share",
        "repeated_bigram_rate",
        "repeated_trigram_rate",
        "duplicate_sentence_rate",
        "token_ratio_to_source",
        "sentence_length_ratio_to_source",
        "paragraph_count_delta_from_source",
    ]
    groups: dict[tuple[object, ...], list[dict[str, object]]] = {}
    for row in rows:
        key = tuple(row[column] for column in group_columns)
        groups.setdefault(key, []).append(row)

    summary_rows = []
    for key, group_rows in sorted(groups.items()):
        out = {column: key[index] for index, column in enumerate(group_columns)}
        out["n_items"] = len(group_rows)
        for metric in metric_columns:
            values = [float(row[metric]) for row in group_rows]
            out[f"{metric}_mean"] = round_float(statistics.fmean(values))
            out[f"{metric}_median"] = round_float(statistics.median(values))
        summary_rows.append(out)
    return summary_rows


def summarize_columns(
    rows: list[dict[str, object]], group_columns: list[str], metric_columns: list[str]
) -> list[dict[str, object]]:
    groups: dict[tuple[object, ...], list[dict[str, object]]] = {}
    for row in rows:
        key = tuple(row[column] for column in group_columns)
        groups.setdefault(key, []).append(row)

    summary_rows = []
    for key, group_rows in sorted(groups.items()):
        out = {column: key[index] for index, column in enumerate(group_columns)}
        out["n_items"] = len(group_rows)
        for metric in metric_columns:
            values = [float(row[metric]) for row in group_rows]
            out[f"{metric}_mean"] = round_float(statistics.fmean(values))
            out[f"{metric}_median"] = round_float(statistics.median(values))
        summary_rows.append(out)
    return summary_rows


def select_qualitative_examples(
    merged_rows: list[dict[str, object]], delta_rows: list[dict[str, object]], limit_per_reason: int = 8
) -> list[dict[str, object]]:
    merged_by_id = {row["id"]: row for row in merged_rows}
    examples: list[dict[str, object]] = []

    reasons = [
        ("strong_compression_vs_human", "token_count_ratio_vs_human", False),
        ("strong_expansion_vs_human", "token_count_ratio_vs_human", True),
        ("higher_repetition_vs_human", "repeated_bigram_rate_delta_vs_human", True),
        ("lower_entropy_vs_human", "token_entropy_delta_vs_human", False),
        ("longer_sentences_vs_human", "mean_sentence_length_delta_vs_human", True),
    ]

    seen: set[tuple[object, object, str]] = set()
    for reason, metric, descending in reasons:
        sorted_rows = sorted(delta_rows, key=lambda row: float(row.get(metric, 0.0)), reverse=descending)
        for row in sorted_rows[:limit_per_reason]:
            item_id = row["id"]
            condition = row["condition"]
            key = (item_id, condition, reason)
            if key in seen:
                continue
            seen.add(key)
            merged = merged_by_id[item_id]
            examples.append(
                {
                    "id": item_id,
                    "condition": condition,
                    "direction": row["direction"],
                    "topic": row["topic"],
                    "text_type": row["text_type"],
                    "reason": reason,
                    "metric": metric,
                    "metric_value": row.get(metric, ""),
                    "source_text": merged["source_text"],
                    "human_translation": merged.get("human_translation", ""),
                    "comparison_translation": merged.get(f"{condition}_translation", ""),
                }
            )
    return examples


def format_summary_table(rows: list[dict[str, object]], columns: list[str]) -> str:
    header = "| " + " | ".join(columns) + " |"
    divider = "| " + " | ".join(["---"] * len(columns)) + " |"
    body = []
    for row in rows:
        body.append("| " + " | ".join(str(row.get(column, "")) for column in columns) + " |")
    return "\n".join([header, divider] + body)


def condition_highlights(summary_rows: list[dict[str, object]], target_language: str) -> list[str]:
    rows = [row for row in summary_rows if row["target_language"] == target_language]
    highlights = []
    metrics = [
        ("mean_sentence_length_mean", "sentence length"),
        ("token_entropy_mean", "entropy"),
        ("mattr_50_mean", "lexical richness"),
        ("repeated_bigram_rate_mean", "bigram repetition"),
        ("token_ratio_to_source_mean", "length ratio to source"),
    ]
    for metric, label in metrics:
        if not rows:
            continue
        highest = max(rows, key=lambda row: float(row[metric]))
        lowest = min(rows, key=lambda row: float(row[metric]))
        highlights.append(
            f"- For target `{target_language}`, highest {label}: `{highest['condition']}` "
            f"({highest[metric]}), lowest: `{lowest['condition']}` ({lowest[metric]})."
        )
    return highlights


def write_report(
    path: Path,
    summary_by_condition: list[dict[str, object]],
    summary_by_direction: list[dict[str, object]],
    delta_rows: list[dict[str, object]],
    qualitative_count: int,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    compact_columns = [
        "target_language",
        "condition",
        "n_items",
        "token_count_mean",
        "mean_sentence_length_mean",
        "paragraph_count_mean",
        "token_entropy_mean",
        "mattr_50_mean",
        "repeated_bigram_rate_mean",
        "token_ratio_to_source_mean",
    ]

    delta_columns = [
        "target_language",
        "condition",
        "n_items",
        "token_count_ratio_vs_human_mean",
        "mean_sentence_length_ratio_vs_human_mean",
        "token_entropy_delta_vs_human_mean",
        "mattr_50_delta_vs_human_mean",
        "repeated_bigram_rate_delta_vs_human_mean",
    ]
    delta_metric_columns = [column.removesuffix("_mean") for column in delta_columns if column.endswith("_mean")]
    delta_summary = summarize_columns(delta_rows, ["target_language", "condition"], delta_metric_columns)

    lines = [
        "# Translation Style Analysis Findings",
        "",
        "This report compares the final human, Google, OpenAI, and open-source translation outputs "
        "for the 250-item news translation study dataset.",
        "",
        "## Metrics Used",
        "",
        "- Sentence length: sentence count and average tokens per sentence.",
        "- Paragraph structure: paragraph count and average paragraph length.",
        "- Entropy: Shannon token entropy and normalized entropy.",
        "- Simplification proxies: token length ratio, sentence-length ratio, entropy shifts, and lexical richness shifts.",
        "- Repetition: repeated token, bigram, trigram, and duplicate-sentence rates.",
        "- Lexical richness: type-token ratio, root type-token ratio, MATTR-50, and hapax rate.",
        "",
        "## Summary By Target Language And Condition",
        "",
        format_summary_table(summary_by_condition, compact_columns),
        "",
        "## Machine Conditions Compared With Human Translation",
        "",
        format_summary_table(delta_summary, delta_columns),
        "",
        "## Automated Highlights",
        "",
        *condition_highlights(summary_by_condition, "ar"),
        *condition_highlights(summary_by_condition, "en"),
        "",
        "## Qualitative Review",
        "",
        f"A qualitative review table with {qualitative_count} rows was written to "
        "`qualitative_review_examples.csv`. It contains examples selected because they show "
        "large compression/expansion, entropy shifts, repetition shifts, or sentence-length shifts "
        "relative to the human translation.",
        "",
        "Suggested qualitative procedure:",
        "",
        "1. Review examples by direction (`ar_to_en` and `en_to_ar`).",
        "2. Compare each machine output against the human translation and the source text.",
        "3. Mark whether the metric difference reflects useful concision, oversimplification, redundancy, or unnatural style.",
        "4. Use the quantitative tables to support broad trends, and the example table for close reading.",
        "",
        "## Caution",
        "",
        "Token-based metrics are useful for systematic comparison, but Arabic and English tokenization are not perfectly comparable. "
        "The most reliable comparisons are within the same target language and especially machine outputs compared with the human translation for the same item.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    source_path = Path(args.source)
    output_dir = Path(args.output_dir)
    paths = {
        "human": Path(args.manual),
        "google": Path(args.google),
        "openai": Path(args.openai),
        "opensource": Path(args.opensource),
    }

    source_rows = read_csv(source_path)
    condition_maps = {
        condition: condition_rows(paths[condition], CONDITIONS[condition]["text_column"], condition)
        for condition in CONDITIONS
    }
    merged_rows = build_merged_rows(source_rows, condition_maps)
    metric_rows = build_metrics_rows(merged_rows)
    delta_rows = add_manual_deltas(metric_rows)
    summary_by_condition = summarize(metric_rows, ["target_language", "condition"])
    summary_by_direction = summarize(metric_rows, ["direction", "condition"])
    summary_by_text_type = summarize(metric_rows, ["target_language", "text_type", "condition"])
    qualitative_examples = select_qualitative_examples(merged_rows, delta_rows)

    merged_fields = list(merged_rows[0].keys())
    metric_fields = list(metric_rows[0].keys())
    delta_fields = list(delta_rows[0].keys())
    summary_condition_fields = list(summary_by_condition[0].keys())
    summary_direction_fields = list(summary_by_direction[0].keys())
    summary_text_type_fields = list(summary_by_text_type[0].keys())
    qualitative_fields = list(qualitative_examples[0].keys())

    write_csv(output_dir / "translation_style_merged.csv", merged_rows, merged_fields)
    write_csv(output_dir / "style_metrics_long.csv", metric_rows, metric_fields)
    write_csv(output_dir / "pairwise_deltas_vs_human.csv", delta_rows, delta_fields)
    write_csv(output_dir / "style_summary_by_condition.csv", summary_by_condition, summary_condition_fields)
    write_csv(output_dir / "style_summary_by_direction.csv", summary_by_direction, summary_direction_fields)
    write_csv(output_dir / "style_summary_by_text_type.csv", summary_by_text_type, summary_text_type_fields)
    write_csv(output_dir / "qualitative_review_examples.csv", qualitative_examples, qualitative_fields)
    write_report(
        output_dir / "style_findings_report.md",
        summary_by_condition,
        summary_by_direction,
        delta_rows,
        len(qualitative_examples),
    )

    print(f"Wrote analysis outputs to {output_dir}")
    print(f"Analysed {len(source_rows)} source items across {len(CONDITIONS)} translation conditions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
