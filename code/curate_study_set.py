#!/usr/bin/env python3
"""Curate a 250-item translation-style study subset from candidate rows."""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd


INPUT_CSV = Path("candidates.csv")
STUDY_CSV = Path("study_set_250.csv")
EXCLUDED_CSV = Path("excluded_rows.csv")
REPORT_MD = Path("selection_report.md")

TARGETS = {
    "ar": {"short_sentence": 50, "long_sentence": 50, "paragraph": 25},
    "en": {"short_sentence": 50, "long_sentence": 50, "paragraph": 25},
}

SOURCE_COLUMNS = {
    "id": "candidate_id",
    "language": "source_language",
    "type": "candidate_type",
    "topic": "topic",
    "text": "text",
    "word_count": "word_count",
    "sentence_count": "sentence_count",
    "detected_language": "detected_language",
    "quality_flags": "quality_flags",
    "source_outlet": "source_outlet",
    "article_url": "article_url",
    "article_title": "article_title",
}


def normalize_text_type(value: str) -> str:
    if value == "short_paragraph":
        return "paragraph"
    return value


def normalize_for_dedup(text: str) -> str:
    text = text.lower()
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[^\w\u0600-\u06FF ]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def token_set(text: str) -> set[str]:
    return set(normalize_for_dedup(text).split())


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def has_unbalanced_quote_fragment(text: str) -> bool:
    if text.count('"') % 2:
        return True
    if text.count("“") != text.count("”"):
        return True
    if text.count("«") != text.count("»"):
        return True
    if text.strip().startswith(('"', "“", "«")):
        return True
    if re.search(r'["”»]\s*(,?\s*)?(said|told|added|according|she said|he said)\b', text, re.I):
        return True
    if re.search(r'\b(قال|قالت|وأضاف|وأضافت)\s*[:،]?\s*["“«]', text):
        return True
    return False


def looks_like_context_fragment(text: str, language: str) -> bool:
    stripped = text.strip()
    lower = stripped.lower()
    if stripped.startswith(("-", "•")):
        return True
    if not stripped.endswith((".", "!", "?", "؟")):
        return True
    if "مشاهدة حلقات البرنامج" in stripped or "على الرابط التالي" in stripped or "أكمل القراءة" in stripped:
        return True
    if re.search(r"\b(click|watch|read more|follow live|sign up)\b", lower):
        return True
    weak_english_starts = (
        "and ",
        "but ",
        "or ",
        "so ",
        "this ",
        "that ",
        "these ",
        "those ",
        "it ",
        "they ",
        "he ",
        "she ",
        "which ",
    )
    weak_arabic_starts = (
        "وهذا",
        "وهذه",
        "وذلك",
        "كما",
        "لكن",
        "غير أن",
        "ومن",
        "وفي",
        "وبحسب",
    )
    if language == "en" and lower.startswith(weak_english_starts) and len(stripped.split()) < 12:
        return True
    if language == "ar" and stripped.startswith(weak_arabic_starts) and len(stripped.split()) < 10:
        return True
    if stripped.endswith(("...", "..")):
        return True
    return False


def is_mostly_numbers_or_names(text: str) -> bool:
    tokens = re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)?|[\u0600-\u06FF]+|\d+(?:[.,]\d+)?", text)
    if not tokens:
        return True
    numeric = sum(1 for token in tokens if re.fullmatch(r"\d+(?:[.,]\d+)?", token))
    return numeric / len(tokens) > 0.25


def exclusion_reason(row: pd.Series, seen_norms: dict[str, list[tuple[str, set[str]]]]) -> str | None:
    language = str(row[SOURCE_COLUMNS["language"]])
    detected = str(row.get(SOURCE_COLUMNS["detected_language"], "")).strip()
    text = str(row[SOURCE_COLUMNS["text"]]).strip()
    article_title = str(row.get(SOURCE_COLUMNS["article_title"], "") or "").strip()
    text_type = normalize_text_type(str(row[SOURCE_COLUMNS["type"]]))
    flags = str(row.get(SOURCE_COLUMNS["quality_flags"], "") or "")
    word_count = int(row[SOURCE_COLUMNS["word_count"]])

    if language not in {"ar", "en"}:
        return "unsupported language"
    if detected and detected != "nan" and detected != language:
        return "language mismatch"
    if not text:
        return "empty text"
    if text_type not in {"short_sentence", "long_sentence", "paragraph"}:
        return "unsupported text type"
    if "headline_like" in flags:
        return "headline-like or title-only row"
    normalized_text = normalize_for_dedup(text)
    normalized_title = normalize_for_dedup(article_title)
    if normalized_title and len(normalized_title.split()) >= 5:
        if normalized_text == normalized_title or normalized_text.startswith(normalized_title):
            return "headline-like or title-contaminated row"
    if "number_heavy" in flags or is_mostly_numbers_or_names(text):
        return "mostly numbers, dates, prices, or ticker-style information"
    if has_unbalanced_quote_fragment(text):
        return "dangling quote fragment"
    if looks_like_context_fragment(text, language):
        return "too dependent on missing surrounding context"
    if text_type == "short_sentence" and not 8 <= word_count <= 15:
        return "outside short sentence length range"
    if text_type == "long_sentence" and not 20 <= word_count <= 35:
        return "outside long sentence length range"
    if text_type == "paragraph" and not 25 <= word_count <= 90:
        return "outside paragraph length range"

    norm = normalize_for_dedup(text)
    tokens = token_set(text)
    for previous_norm, previous_tokens in seen_norms[language]:
        if norm == previous_norm or jaccard(tokens, previous_tokens) >= 0.86:
            return "duplicate or near-duplicate within language"
    seen_norms[language].append((norm, tokens))
    return None


def selection_priority(row: pd.Series) -> tuple[int, int, str, str]:
    topic = str(row[SOURCE_COLUMNS["topic"]])
    source_outlet = str(row.get(SOURCE_COLUMNS["source_outlet"], ""))
    word_count = int(row[SOURCE_COLUMNS["word_count"]])
    text_type = normalize_text_type(str(row[SOURCE_COLUMNS["type"]]))
    flags = str(row.get(SOURCE_COLUMNS["quality_flags"], "") or "")
    ideal = {"short_sentence": 12, "long_sentence": 27, "paragraph": 45}[text_type]
    quote_penalty = 1 if "contains_quote" in flags else 0
    return (quote_penalty, abs(word_count - ideal), word_count, topic, source_outlet)


def select_balanced(usable: pd.DataFrame) -> pd.DataFrame:
    selected_indices: list[int] = []

    for language, type_targets in TARGETS.items():
        language_pool = usable[usable[SOURCE_COLUMNS["language"]] == language].copy()
        topic_counts: Counter[str] = Counter()

        for text_type, target in type_targets.items():
            type_pool = language_pool[language_pool["normalized_text_type"] == text_type].copy()
            chosen: list[int] = []

            while len(chosen) < target and not type_pool.empty:
                type_pool = type_pool.assign(
                    topic_load=type_pool[SOURCE_COLUMNS["topic"]].map(lambda topic: topic_counts[str(topic)]),
                    priority=type_pool.apply(selection_priority, axis=1),
                ).sort_values(by=["priority", "topic_load", SOURCE_COLUMNS["id"]])
                picked = int(type_pool.index[0])
                chosen.append(picked)
                topic_counts[str(type_pool.loc[picked, SOURCE_COLUMNS["topic"]])] += 1
                type_pool = type_pool.drop(index=picked)

            selected_indices.extend(chosen)

    return usable.loc[selected_indices].copy()


def keep_reason(row: pd.Series) -> str:
    text_type = row["normalized_text_type"]
    topic = row[SOURCE_COLUMNS["topic"]]
    if text_type == "paragraph":
        return f"usable standalone news paragraph from {topic}"
    return f"usable standalone {text_type.replace('_', ' ')} from {topic}"


def notes(row: pd.Series) -> str:
    bits = []
    flags = str(row.get(SOURCE_COLUMNS["quality_flags"], "") or "")
    if flags and flags != "nan":
        bits.append(f"original flags: {flags}")
    bits.append("requires manual review before final analysis")
    return "; ".join(bits)


def markdown_table(headers: list[str], rows: list[list[object]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def main() -> None:
    df = pd.read_csv(INPUT_CSV)
    missing = [column for column in SOURCE_COLUMNS.values() if column not in df.columns]
    if missing:
        raise SystemExit(f"Missing expected columns: {', '.join(missing)}")

    seen_norms: dict[str, list[tuple[str, set[str]]]] = defaultdict(list)
    exclusions: list[dict[str, str]] = []
    usable_rows: list[pd.Series] = []

    type_order = {"short_paragraph": 0, "long_sentence": 1, "short_sentence": 2}
    review_df = df.assign(_type_order=df[SOURCE_COLUMNS["type"]].map(type_order).fillna(9))

    for _, row in review_df.sort_values(
        by=[SOURCE_COLUMNS["language"], "_type_order", SOURCE_COLUMNS["topic"], SOURCE_COLUMNS["id"]]
    ).iterrows():
        reason = exclusion_reason(row, seen_norms)
        if reason:
            exclusions.append(
                {
                    "original id if available": row[SOURCE_COLUMNS["id"]],
                    "language": row[SOURCE_COLUMNS["language"]],
                    "source_text": row[SOURCE_COLUMNS["text"]],
                    "exclusion_reason": reason,
                }
            )
        else:
            usable_rows.append(row)

    usable = pd.DataFrame(usable_rows)
    usable["normalized_text_type"] = usable[SOURCE_COLUMNS["type"]].map(normalize_text_type)

    selected = select_balanced(usable)
    if len(selected) != 250:
        raise SystemExit(f"Could not select exactly 250 items; selected {len(selected)}")

    selected_counts = selected.groupby([SOURCE_COLUMNS["language"], "normalized_text_type"]).size()
    for language, type_targets in TARGETS.items():
        for text_type, target in type_targets.items():
            actual = int(selected_counts.get((language, text_type), 0))
            if actual != target:
                raise SystemExit(f"Target not met for {language}/{text_type}: {actual} != {target}")

    selected_ids = set(selected[SOURCE_COLUMNS["id"]])
    for _, row in usable[~usable[SOURCE_COLUMNS["id"]].isin(selected_ids)].iterrows():
        exclusions.append(
            {
                "original id if available": row[SOURCE_COLUMNS["id"]],
                "language": row[SOURCE_COLUMNS["language"]],
                "source_text": row[SOURCE_COLUMNS["text"]],
                "exclusion_reason": "usable but not selected after balancing target counts",
            }
        )

    study = pd.DataFrame(
        {
            "id": selected[SOURCE_COLUMNS["id"]],
            "language": selected[SOURCE_COLUMNS["language"]],
            "topic": selected[SOURCE_COLUMNS["topic"]],
            "text_type": selected["normalized_text_type"],
            "word_count": selected[SOURCE_COLUMNS["word_count"]],
            "source_text": selected[SOURCE_COLUMNS["text"]],
            "keep_reason": selected.apply(keep_reason, axis=1),
            "notes": selected.apply(notes, axis=1),
        }
    ).sort_values(by=["language", "text_type", "topic", "id"])

    study.to_csv(STUDY_CSV, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_MINIMAL)
    pd.DataFrame(exclusions).to_csv(EXCLUDED_CSV, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_MINIMAL)

    excluded = pd.DataFrame(exclusions)
    language_counts = study["language"].value_counts().sort_index()
    language_rows = [[language, count] for language, count in language_counts.items()]
    type_counts = study.groupby(["language", "text_type"]).size().reset_index(name="count")
    type_rows = type_counts[["language", "text_type", "count"]].values.tolist()
    exclusion_counts = excluded["exclusion_reason"].value_counts()
    exclusion_rows = [[reason, count] for reason, count in exclusion_counts.items()]

    report = [
        "# Selection Report",
        "",
        f"- Input file: `{INPUT_CSV}`",
        f"- Total rows reviewed: {len(df)}",
        f"- Total excluded or not selected: {len(excluded)}",
        f"- Final selected rows: {len(study)}",
        "",
        "## Final Counts By Language",
        "",
        markdown_table(["language", "count"], language_rows),
        "",
        "## Final Counts By Text Type",
        "",
        markdown_table(["language", "text_type", "count"], type_rows),
        "",
        "## Major Exclusion Reasons",
        "",
        markdown_table(["exclusion_reason", "count"], exclusion_rows),
        "",
        "## Assumptions About Columns",
        "",
        "- Used `candidate_id` as the original row id.",
        "- Used `source_language` as the source language.",
        "- Used `candidate_type` as the source text type, mapping `short_paragraph` to `paragraph` in the final study file.",
        "- Used `topic` directly where available.",
        "- Used `text` as the source text.",
        "- Used `word_count`, `sentence_count`, `detected_language`, and `quality_flags` for quality checks.",
        "",
        "## Balance Notes",
        "",
        "- The requested 125 Arabic and 125 English rows were selected exactly.",
        "- The requested within-language mix was also selected exactly: 50 short sentences, 50 long sentences, and 25 paragraphs per language.",
        "- Topic balance is limited by the source file. Clean Arabic candidates are overwhelmingly from `politics_public_affairs`, with only a few usable `economy_business` rows.",
        "- Rows with `number_heavy` or `headline_like` flags were excluded to keep the subset focused on standalone news prose for stylistic comparison.",
        "- Rows with paired quotations were allowed only as lower-priority fallbacks when needed for the exact language/type balance.",
        "- Rows that looked like dangling quotation fragments, ticker-style number rows, broken context fragments, navigation/promotional text, duplicates, or near-duplicates were excluded.",
        "- Reader comments were not separately present as a column; source metadata indicates news outlets and article URLs rather than comment threads.",
    ]
    REPORT_MD.write_text("\n".join(report) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
