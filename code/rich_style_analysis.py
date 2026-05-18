#!/usr/bin/env python3
"""Generate deeper quantitative tables, qualitative examples, and SVG figures."""

from __future__ import annotations

import argparse
import csv
import html
import math
import re
import statistics
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


CONDITION_ORDER = ["human", "google", "openai", "opensource"]
CONDITION_LABELS = {
    "human": "Human",
    "google": "Google",
    "openai": "OpenAI",
    "opensource": "Open-source",
}
TARGET_LABELS = {"ar": "Arabic target", "en": "English target"}
TEXT_TYPE_LABELS = {
    "short_sentence": "Short sentence",
    "long_sentence": "Long sentence",
    "paragraph": "Paragraph",
}
COLORS = {
    "human": "#374151",
    "google": "#2563eb",
    "openai": "#16a34a",
    "opensource": "#dc2626",
    "ar": "#0f766e",
    "en": "#b45309",
}

CORE_METRICS = [
    "token_count",
    "sentence_count",
    "paragraph_count",
    "mean_sentence_length",
    "mean_paragraph_length",
    "token_entropy",
    "normalized_entropy",
    "type_token_ratio",
    "root_type_token_ratio",
    "mattr_50",
    "hapax_rate",
    "repeated_token_rate",
    "top_token_share",
    "repeated_bigram_rate",
    "repeated_trigram_rate",
    "duplicate_sentence_rate",
    "token_ratio_to_source",
    "sentence_length_ratio_to_source",
]

PAIRWISE_METRICS = [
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
]

FIGURE_METRICS = [
    ("token_count", "Mean Token Count"),
    ("mean_sentence_length", "Mean Sentence Length"),
    ("token_entropy", "Token Entropy"),
    ("mattr_50", "Lexical Richness (MATTR-50)"),
    ("repeated_bigram_rate", "Repeated Bigram Rate"),
    ("token_ratio_to_source", "Length Ratio To Source"),
]


def default_analysis_dir() -> Path:
    local = Path("research_general/style_analysis")
    package = Path("analysis")
    if (local / "style_metrics_long.csv").exists():
        return local
    return package


def default_source_path() -> Path:
    local = Path("research_general/final_dataset/study_set_250.csv")
    package = Path("data/study_set_250.csv")
    if local.exists():
        return local
    return package


def parse_args() -> argparse.Namespace:
    analysis_dir = default_analysis_dir()
    parser = argparse.ArgumentParser(description="Generate rich style-analysis tables and SVG figures.")
    parser.add_argument("--analysis-dir", default=str(analysis_dir), help="Directory containing basic style analysis CSVs.")
    parser.add_argument("--source", default=str(default_source_path()), help="Path to study_set_250.csv.")
    parser.add_argument("--output-dir", default=None, help="Output directory. Defaults to ANALYSIS_DIR/advanced.")
    return parser.parse_args()


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig")


def write_df(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def round4(value: float) -> float:
    if pd.isna(value) or math.isinf(float(value)):
        return 0.0
    return round(float(value), 4)


def bootstrap_ci(values: Iterable[float], iterations: int = 1200, seed: int = 13) -> tuple[float, float]:
    arr = np.asarray([value for value in values if not pd.isna(value)], dtype=float)
    if len(arr) == 0:
        return 0.0, 0.0
    if len(arr) == 1:
        return round4(arr[0]), round4(arr[0])
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(arr), size=(iterations, len(arr)))
    means = arr[indices].mean(axis=1)
    return round4(np.percentile(means, 2.5)), round4(np.percentile(means, 97.5))


def normal_p_value(z_value: float) -> float:
    if pd.isna(z_value) or math.isinf(z_value):
        return 1.0
    return round4(math.erfc(abs(float(z_value)) / math.sqrt(2)))


def describe(values: pd.Series) -> dict[str, float]:
    clean = values.dropna().astype(float)
    if clean.empty:
        return {
            "n": 0,
            "mean": 0.0,
            "median": 0.0,
            "sd": 0.0,
            "q1": 0.0,
            "q3": 0.0,
            "min": 0.0,
            "max": 0.0,
            "ci95_low": 0.0,
            "ci95_high": 0.0,
        }
    ci_low, ci_high = bootstrap_ci(clean)
    return {
        "n": int(len(clean)),
        "mean": round4(clean.mean()),
        "median": round4(clean.median()),
        "sd": round4(clean.std(ddof=1) if len(clean) > 1 else 0.0),
        "q1": round4(clean.quantile(0.25)),
        "q3": round4(clean.quantile(0.75)),
        "min": round4(clean.min()),
        "max": round4(clean.max()),
        "ci95_low": ci_low,
        "ci95_high": ci_high,
    }


def descriptive_stats(metrics: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    group_cols = ["target_language", "text_type", "condition"]
    for group_key, group in metrics.groupby(group_cols, sort=True):
        base = dict(zip(group_cols, group_key))
        for metric in CORE_METRICS:
            row = dict(base)
            row["metric"] = metric
            row.update(describe(group[metric]))
            rows.append(row)
    return pd.DataFrame(rows)


def paired_tests(delta: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    group_cols = ["target_language", "text_type", "condition"]
    for group_key, group in delta.groupby(group_cols, sort=True):
        base = dict(zip(group_cols, group_key))
        for metric in PAIRWISE_METRICS:
            delta_col = f"{metric}_delta_vs_human"
            ratio_col = f"{metric}_ratio_vs_human"
            if delta_col not in group:
                continue
            values = group[delta_col].dropna().astype(float)
            if values.empty:
                continue
            sd = values.std(ddof=1) if len(values) > 1 else 0.0
            se = sd / math.sqrt(len(values)) if len(values) > 1 else 0.0
            mean_delta = values.mean()
            z_value = mean_delta / se if se else 0.0
            ci_low, ci_high = bootstrap_ci(values)
            ratio_values = group[ratio_col].dropna().astype(float) if ratio_col in group else pd.Series(dtype=float)
            row = dict(base)
            row.update(
                {
                    "metric": metric,
                    "n": int(len(values)),
                    "mean_delta": round4(mean_delta),
                    "median_delta": round4(values.median()),
                    "sd_delta": round4(sd),
                    "ci95_low": ci_low,
                    "ci95_high": ci_high,
                    "approx_z": round4(z_value),
                    "approx_p_normal": normal_p_value(z_value),
                    "cohen_dz": round4(mean_delta / sd if sd else 0.0),
                    "machine_higher_rate": round4((values > 0).mean()),
                    "mean_ratio_vs_human": round4(ratio_values.mean()) if not ratio_values.empty else "",
                    "interpretation": interpret_delta(metric, mean_delta),
                }
            )
            rows.append(row)
    return pd.DataFrame(rows)


def interpret_delta(metric: str, mean_delta: float) -> str:
    if abs(mean_delta) < 0.0005:
        return "near human baseline"
    direction = "higher" if mean_delta > 0 else "lower"
    if metric in {"token_count", "mean_sentence_length", "sentence_count", "paragraph_count"}:
        return f"{direction} structural length than human"
    if metric in {"token_entropy", "normalized_entropy", "type_token_ratio", "mattr_50"}:
        return f"{direction} lexical/information diversity than human"
    if "repeated" in metric or metric == "duplicate_sentence_rate":
        return f"{direction} repetition than human"
    return f"{direction} than human"


def model_similarity(metrics: pd.DataFrame) -> pd.DataFrame:
    machine = metrics[metrics["condition"] != "human"].copy()
    human = metrics[metrics["condition"] == "human"].copy()
    join_cols = ["id", "target_language", "text_type", "topic"]
    merged = machine.merge(human, on=join_cols, suffixes=("_machine", "_human"))
    metric_groups = {
        "length_structure": ["token_count", "mean_sentence_length", "sentence_count", "paragraph_count"],
        "lexical_entropy": ["token_entropy", "normalized_entropy", "mattr_50", "type_token_ratio"],
        "repetition": ["repeated_token_rate", "repeated_bigram_rate", "repeated_trigram_rate"],
    }
    rows: list[dict[str, object]] = []
    for (target, text_type, condition), group in merged.groupby(
        ["target_language", "text_type", "condition_machine"], sort=True
    ):
        row: dict[str, object] = {
            "target_language": target,
            "text_type": text_type,
            "condition": condition,
            "n": int(len(group)),
        }
        all_scores = []
        for group_name, metric_names in metric_groups.items():
            scores = []
            for metric in metric_names:
                human_values = human[human["target_language"] == target][metric].astype(float)
                scale = human_values.std(ddof=1)
                if not scale or pd.isna(scale):
                    scale = max(abs(human_values.mean()), 1.0)
                diff = (group[f"{metric}_machine"].astype(float) - group[f"{metric}_human"].astype(float)).abs() / scale
                scores.extend(diff.tolist())
            row[f"{group_name}_distance"] = round4(np.mean(scores) if scores else 0.0)
            all_scores.extend(scores)
        row["overall_distance_to_human"] = round4(np.mean(all_scores) if all_scores else 0.0)
        rows.append(row)
    df = pd.DataFrame(rows)
    df["rank_within_target_text_type"] = df.groupby(["target_language", "text_type"])["overall_distance_to_human"].rank(
        method="dense", ascending=True
    )
    return df.sort_values(["target_language", "text_type", "rank_within_target_text_type"])


def topic_summary(metrics: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    selected = ["token_count", "mean_sentence_length", "token_entropy", "mattr_50", "repeated_bigram_rate"]
    for group_key, group in metrics.groupby(["topic", "target_language", "condition"], sort=True):
        row = dict(zip(["topic", "target_language", "condition"], group_key))
        row["n"] = len(group)
        for metric in selected:
            row[f"{metric}_mean"] = round4(group[metric].mean())
        rows.append(row)
    return pd.DataFrame(rows)


def paragraph_summary(metrics: pd.DataFrame, tests: pd.DataFrame) -> pd.DataFrame:
    paragraph = metrics[metrics["text_type"] == "paragraph"]
    rows: list[dict[str, object]] = []
    for group_key, group in paragraph.groupby(["target_language", "condition"], sort=True):
        row = dict(zip(["target_language", "condition"], group_key))
        row["n"] = len(group)
        for metric in ["token_count", "sentence_count", "mean_sentence_length", "token_entropy", "mattr_50", "repeated_bigram_rate"]:
            row[f"{metric}_mean"] = round4(group[metric].mean())
        rows.append(row)
    out = pd.DataFrame(rows)
    paragraph_tests = tests[(tests["text_type"] == "paragraph") & (tests["metric"].isin(["token_count", "token_entropy", "mattr_50", "repeated_bigram_rate"]))]
    return out.merge(
        paragraph_tests.pivot_table(
            index=["target_language", "condition"],
            columns="metric",
            values="mean_delta",
            aggfunc="first",
        )
        .add_suffix("_delta_vs_human")
        .reset_index(),
        how="left",
        on=["target_language", "condition"],
    )


def metric_correlations(metrics: pd.DataFrame) -> pd.DataFrame:
    selected = [
        "token_count",
        "mean_sentence_length",
        "token_entropy",
        "mattr_50",
        "repeated_token_rate",
        "repeated_bigram_rate",
        "top_token_share",
    ]
    rows: list[dict[str, object]] = []
    for group_key, group in metrics.groupby(["target_language", "condition"], sort=True):
        numeric = group[selected].astype(float)
        corr = numeric.corr()
        for left in selected:
            for right in selected:
                if left >= right:
                    continue
                rows.append(
                    {
                        "target_language": group_key[0],
                        "condition": group_key[1],
                        "metric_x": left,
                        "metric_y": right,
                        "pearson_r": round4(corr.loc[left, right]),
                    }
                )
    return pd.DataFrame(rows)


def model_rankings(summary: pd.DataFrame) -> pd.DataFrame:
    metrics = {
        "token_count_mean": "higher means longer output",
        "mean_sentence_length_mean": "higher means longer sentences",
        "token_entropy_mean": "higher means more token uncertainty/diversity",
        "mattr_50_mean": "higher means richer moving-window vocabulary",
        "repeated_bigram_rate_mean": "higher means more local repetition",
        "token_ratio_to_source_mean": "higher means more expansion relative to source",
    }
    rows: list[dict[str, object]] = []
    for target, group in summary.groupby("target_language", sort=True):
        for metric, meaning in metrics.items():
            ranked = group.sort_values(metric, ascending=False)
            for rank, (_, row) in enumerate(ranked.iterrows(), start=1):
                rows.append(
                    {
                        "target_language": target,
                        "metric": metric,
                        "rank_high_to_low": rank,
                        "condition": row["condition"],
                        "value": round4(row[metric]),
                        "meaning": meaning,
                    }
                )
    return pd.DataFrame(rows)


def extreme_examples(delta: pd.DataFrame, merged: pd.DataFrame, output_limit: int = 12) -> pd.DataFrame:
    text_lookup = merged.set_index("id").to_dict(orient="index")
    specs = [
        ("token_count_ratio_vs_human", "largest length ratio shift", True),
        ("token_count_ratio_vs_human", "smallest length ratio shift", False),
        ("token_entropy_delta_vs_human", "largest entropy increase", True),
        ("token_entropy_delta_vs_human", "largest entropy decrease", False),
        ("repeated_bigram_rate_delta_vs_human", "largest repetition increase", True),
        ("mattr_50_delta_vs_human", "largest lexical richness decrease", False),
        ("mean_sentence_length_delta_vs_human", "largest sentence-length increase", True),
    ]
    rows: list[dict[str, object]] = []
    seen: set[tuple[str, str, str]] = set()
    for metric, reason, descending in specs:
        ranked = delta.sort_values(metric, ascending=not descending).head(output_limit)
        for _, row in ranked.iterrows():
            key = (row["id"], row["condition"], reason)
            if key in seen:
                continue
            seen.add(key)
            texts = text_lookup.get(row["id"], {})
            condition = row["condition"]
            rows.append(
                {
                    "id": row["id"],
                    "condition": condition,
                    "direction": row["direction"],
                    "topic": row["topic"],
                    "text_type": row["text_type"],
                    "reason": reason,
                    "metric": metric,
                    "metric_value": round4(row[metric]),
                    "source_text": texts.get("source_text", ""),
                    "human_translation": texts.get("human_translation", ""),
                    "comparison_translation": texts.get(f"{condition}_translation", ""),
                }
            )
    return pd.DataFrame(rows)


def normalize_for_overlap(text: object) -> str:
    normalized = str(text or "").strip().lower()
    normalized = re.sub(r"\s+", " ", normalized)
    normalized = re.sub(r"[\"'“”‘’.,!?؟،؛:;()\[\]{}ـ-]+", "", normalized)
    return normalized.strip()


def token_set(text: object) -> set[str]:
    normalized = normalize_for_overlap(text)
    return set(re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)?|[\u0600-\u06FF]+|\d+(?:[.,]\d+)?", normalized))


def jaccard_similarity(left: object, right: object) -> float:
    left_tokens = token_set(left)
    right_tokens = token_set(right)
    if not left_tokens and not right_tokens:
        return 1.0
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def overlap_audit(merged: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, object]] = []
    for _, row in merged.iterrows():
        human_text = row.get("human_translation", "")
        human_norm = normalize_for_overlap(human_text)
        for condition in ["google", "openai", "opensource"]:
            machine_text = row.get(f"{condition}_translation", "")
            machine_norm = normalize_for_overlap(machine_text)
            rows.append(
                {
                    "id": row["id"],
                    "condition": condition,
                    "target_language": row["target_language"],
                    "direction": row["direction"],
                    "topic": row["topic"],
                    "text_type": row["text_type"],
                    "exact_match": str(human_text).strip() == str(machine_text).strip(),
                    "normalized_exact_match": human_norm == machine_norm,
                    "token_jaccard": round4(jaccard_similarity(human_text, machine_text)),
                    "human_char_count": len(str(human_text)),
                    "machine_char_count": len(str(machine_text)),
                    "source_text": row.get("source_text", ""),
                    "human_translation": human_text,
                    "machine_translation": machine_text,
                }
            )
    audit = pd.DataFrame(rows)
    summary_rows = []
    for group_key, group in audit.groupby(["target_language", "text_type", "condition"], sort=True):
        summary_rows.append(
            {
                "target_language": group_key[0],
                "text_type": group_key[1],
                "condition": group_key[2],
                "n": len(group),
                "exact_match_count": int(group["exact_match"].sum()),
                "exact_match_rate": round4(group["exact_match"].mean()),
                "normalized_exact_match_count": int(group["normalized_exact_match"].sum()),
                "normalized_exact_match_rate": round4(group["normalized_exact_match"].mean()),
                "mean_token_jaccard": round4(group["token_jaccard"].mean()),
                "high_overlap_count_jaccard_ge_0_90": int((group["token_jaccard"] >= 0.9).sum()),
                "high_overlap_rate_jaccard_ge_0_90": round4((group["token_jaccard"] >= 0.9).mean()),
            }
        )
    summary = pd.DataFrame(summary_rows)
    return audit, summary


def svg_header(width: int, height: int) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<style>",
        "text{font-family:Arial,Helvetica,sans-serif;fill:#111827}",
        ".title{font-size:22px;font-weight:700}",
        ".subtitle{font-size:13px;fill:#4b5563}",
        ".axis{stroke:#374151;stroke-width:1}",
        ".grid{stroke:#e5e7eb;stroke-width:1}",
        ".tick{font-size:11px;fill:#4b5563}",
        ".label{font-size:12px;fill:#374151}",
        ".legend{font-size:12px;fill:#111827}",
        "</style>",
    ]


def write_svg(path: Path, width: int, height: int, elements: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(svg_header(width, height) + elements + ["</svg>"]), encoding="utf-8")


def nice_max(value: float) -> float:
    if value <= 0:
        return 1.0
    exp = math.floor(math.log10(value))
    base = 10**exp
    for step in [1, 2, 5, 10]:
        if value <= step * base:
            return step * base
    return 10 * base


def grouped_bar_svg(
    df: pd.DataFrame,
    path: Path,
    title: str,
    value_col: str,
    group_col: str,
    series_col: str = "condition",
    panel_col: str | None = None,
    y_label: str = "",
) -> None:
    width, height = 1200, 620
    margin = {"left": 78, "right": 30, "top": 86, "bottom": 110}
    panels = list(df[panel_col].drop_duplicates()) if panel_col else [None]
    panel_gap = 42
    plot_width = width - margin["left"] - margin["right"]
    panel_width = (plot_width - panel_gap * (len(panels) - 1)) / len(panels)
    plot_height = height - margin["top"] - margin["bottom"]
    y_max = nice_max(float(df[value_col].max()) * 1.12)
    elements = [
        f'<text class="title" x="{margin["left"]}" y="34">{esc(title)}</text>',
        f'<text class="subtitle" x="{margin["left"]}" y="58">{esc(y_label)}</text>',
    ]
    all_series = list(df[series_col].drop_duplicates())
    ordered_series = [condition for condition in CONDITION_ORDER if condition in set(all_series)]
    series_fallback = [series for series in all_series if series not in ordered_series]
    global_series_values = ordered_series + series_fallback

    for p_index, panel in enumerate(panels):
        panel_df = df[df[panel_col] == panel] if panel_col else df
        x_values = list(panel_df[group_col].drop_duplicates())
        x0 = margin["left"] + p_index * (panel_width + panel_gap)
        y0 = margin["top"]
        for tick in range(0, 6):
            value = y_max * tick / 5
            y = y0 + plot_height - (value / y_max) * plot_height
            elements.append(f'<line class="grid" x1="{x0}" y1="{y:.1f}" x2="{x0 + panel_width}" y2="{y:.1f}"/>')
            elements.append(f'<text class="tick" x="{x0 - 8}" y="{y + 4:.1f}" text-anchor="end">{value:.2g}</text>')
        elements.append(f'<line class="axis" x1="{x0}" y1="{y0 + plot_height}" x2="{x0 + panel_width}" y2="{y0 + plot_height}"/>')
        elements.append(f'<line class="axis" x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0 + plot_height}"/>')
        if panel_col:
            elements.append(f'<text class="label" x="{x0 + panel_width / 2:.1f}" y="{y0 - 18}" text-anchor="middle">{esc(TARGET_LABELS.get(str(panel), panel))}</text>')
        cluster_width = panel_width / max(1, len(x_values))
        panel_series = set(panel_df[series_col])
        series_values = [series for series in global_series_values if series in panel_series]
        bar_width = min(28, cluster_width / (len(series_values) + 1.4))
        for x_index, x_value in enumerate(x_values):
            cluster_center = x0 + cluster_width * x_index + cluster_width / 2
            for s_index, series in enumerate(series_values):
                row = panel_df[(panel_df[group_col] == x_value) & (panel_df[series_col] == series)]
                if row.empty:
                    continue
                value = float(row.iloc[0][value_col])
                bar_height = (value / y_max) * plot_height
                x = cluster_center + (s_index - (len(series_values) - 1) / 2) * (bar_width + 4) - bar_width / 2
                y = y0 + plot_height - bar_height
                elements.append(
                    f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_width:.1f}" height="{bar_height:.1f}" fill="{COLORS.get(series, "#6b7280")}"/>'
                )
            label = TEXT_TYPE_LABELS.get(
                str(x_value), TARGET_LABELS.get(str(x_value), CONDITION_LABELS.get(str(x_value), str(x_value)))
            )
            elements.append(
                f'<text class="tick" x="{cluster_center:.1f}" y="{y0 + plot_height + 20}" text-anchor="middle">{esc(label)}</text>'
            )

    legend_x = margin["left"]
    legend_y = height - 38
    for index, condition in enumerate(global_series_values):
        x = legend_x + index * 135
        elements.append(f'<rect x="{x}" y="{legend_y - 11}" width="14" height="14" fill="{COLORS.get(condition, "#6b7280")}"/>')
        label = CONDITION_LABELS.get(str(condition), TARGET_LABELS.get(str(condition), str(condition)))
        elements.append(f'<text class="legend" x="{x + 20}" y="{legend_y}">{esc(label)}</text>')
    write_svg(path, width, height, elements)


def heatmap_svg(df: pd.DataFrame, path: Path, title: str) -> None:
    metrics = [
        "token_count_ratio_vs_human_mean",
        "mean_sentence_length_ratio_vs_human_mean",
        "token_entropy_delta_vs_human_mean",
        "mattr_50_delta_vs_human_mean",
        "repeated_bigram_rate_delta_vs_human_mean",
    ]
    labels = ["Len ratio", "Sent len ratio", "Entropy delta", "MATTR delta", "Bigram rep delta"]
    rows = df.sort_values(["target_language", "condition"]).reset_index(drop=True)
    width, height = 1050, 440
    margin = {"left": 210, "right": 40, "top": 78, "bottom": 55}
    cell_w = (width - margin["left"] - margin["right"]) / len(metrics)
    cell_h = (height - margin["top"] - margin["bottom"]) / len(rows)
    max_abs = {metric: max(abs(float(rows[metric].min())), abs(float(rows[metric].max())), 1e-9) for metric in metrics}
    elements = [
        f'<text class="title" x="{margin["left"]}" y="34">{esc(title)}</text>',
        f'<text class="subtitle" x="{margin["left"]}" y="56">Blue means higher than human; red means lower than human. Ratios are centered at 1.0.</text>',
    ]
    for c, label in enumerate(labels):
        x = margin["left"] + c * cell_w + cell_w / 2
        elements.append(f'<text class="tick" x="{x:.1f}" y="{margin["top"] - 14}" text-anchor="middle">{esc(label)}</text>')
    for r, row in rows.iterrows():
        y = margin["top"] + r * cell_h
        row_label = f"{TARGET_LABELS.get(row['target_language'], row['target_language'])} - {CONDITION_LABELS.get(row['condition'], row['condition'])}"
        elements.append(f'<text class="label" x="{margin["left"] - 10}" y="{y + cell_h / 2 + 4:.1f}" text-anchor="end">{esc(row_label)}</text>')
        for c, metric in enumerate(metrics):
            raw = float(row[metric])
            centered = raw - 1.0 if "ratio" in metric else raw
            intensity = min(1.0, abs(centered) / (max_abs[metric] if "ratio" not in metric else max_abs[metric] - 1.0 or 1e-9))
            if centered >= 0:
                color = blend("#f9fafb", "#2563eb", intensity)
            else:
                color = blend("#f9fafb", "#dc2626", intensity)
            x = margin["left"] + c * cell_w
            elements.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell_w - 2:.1f}" height="{cell_h - 2:.1f}" fill="{color}"/>')
            elements.append(f'<text class="tick" x="{x + cell_w / 2:.1f}" y="{y + cell_h / 2 + 4:.1f}" text-anchor="middle">{raw:.3f}</text>')
    write_svg(path, width, height, elements)


def blend(start_hex: str, end_hex: str, amount: float) -> str:
    amount = max(0.0, min(1.0, amount))
    start = tuple(int(start_hex[i : i + 2], 16) for i in (1, 3, 5))
    end = tuple(int(end_hex[i : i + 2], 16) for i in (1, 3, 5))
    mixed = tuple(round(start[i] + (end[i] - start[i]) * amount) for i in range(3))
    return "#" + "".join(f"{value:02x}" for value in mixed)


def scatter_svg(df: pd.DataFrame, path: Path, title: str, x_col: str, y_col: str, x_label: str, y_label: str) -> None:
    width, height = 1180, 560
    margin = {"left": 78, "right": 35, "top": 76, "bottom": 78}
    panels = ["ar", "en"]
    panel_gap = 45
    panel_w = (width - margin["left"] - margin["right"] - panel_gap) / 2
    plot_h = height - margin["top"] - margin["bottom"]
    x_min, x_max = float(df[x_col].min()), float(df[x_col].max())
    y_min, y_max = float(df[y_col].min()), float(df[y_col].max())
    x_pad = (x_max - x_min) * 0.08 or 1
    y_pad = (y_max - y_min) * 0.08 or 1
    x_min -= x_pad
    x_max += x_pad
    y_min -= y_pad
    y_max += y_pad
    elements = [
        f'<text class="title" x="{margin["left"]}" y="34">{esc(title)}</text>',
        f'<text class="subtitle" x="{margin["left"]}" y="56">{esc(x_label)} vs {esc(y_label)}</text>',
    ]
    for p_index, target in enumerate(panels):
        x0 = margin["left"] + p_index * (panel_w + panel_gap)
        y0 = margin["top"]
        panel = df[df["target_language"] == target]
        elements.append(f'<text class="label" x="{x0 + panel_w / 2:.1f}" y="{y0 - 16}" text-anchor="middle">{TARGET_LABELS[target]}</text>')
        elements.append(f'<rect x="{x0}" y="{y0}" width="{panel_w}" height="{plot_h}" fill="#ffffff" stroke="#d1d5db"/>')
        for tick in range(0, 5):
            y = y0 + plot_h - tick * plot_h / 4
            elements.append(f'<line class="grid" x1="{x0}" y1="{y:.1f}" x2="{x0 + panel_w}" y2="{y:.1f}"/>')
        for _, row in panel.iterrows():
            x = x0 + (float(row[x_col]) - x_min) / (x_max - x_min) * panel_w
            y = y0 + plot_h - (float(row[y_col]) - y_min) / (y_max - y_min) * plot_h
            color = COLORS.get(row["condition"], "#6b7280")
            elements.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="{color}" opacity="0.58"/>')
        elements.append(f'<text class="tick" x="{x0 + panel_w / 2:.1f}" y="{y0 + plot_h + 38}" text-anchor="middle">{esc(x_label)}</text>')
    elements.append(
        f'<text class="tick" x="22" y="{margin["top"] + plot_h / 2:.1f}" transform="rotate(-90 22,{margin["top"] + plot_h / 2:.1f})" text-anchor="middle">{esc(y_label)}</text>'
    )
    legend_y = height - 24
    for index, condition in enumerate(CONDITION_ORDER):
        x = margin["left"] + index * 135
        elements.append(f'<circle cx="{x + 7}" cy="{legend_y - 5}" r="6" fill="{COLORS[condition]}" opacity="0.75"/>')
        elements.append(f'<text class="legend" x="{x + 20}" y="{legend_y}">{CONDITION_LABELS[condition]}</text>')
    write_svg(path, width, height, elements)


def boxplot_svg(df: pd.DataFrame, path: Path, title: str, metric: str, y_label: str) -> None:
    width, height = 1200, 610
    margin = {"left": 82, "right": 30, "top": 78, "bottom": 110}
    panels = ["ar", "en"]
    panel_gap = 44
    panel_w = (width - margin["left"] - margin["right"] - panel_gap) / 2
    plot_h = height - margin["top"] - margin["bottom"]
    y_max = nice_max(float(df[metric].max()) * 1.12)
    elements = [
        f'<text class="title" x="{margin["left"]}" y="34">{esc(title)}</text>',
        f'<text class="subtitle" x="{margin["left"]}" y="56">{esc(y_label)}</text>',
    ]
    for p_index, target in enumerate(panels):
        x0 = margin["left"] + p_index * (panel_w + panel_gap)
        y0 = margin["top"]
        panel = df[df["target_language"] == target]
        elements.append(f'<text class="label" x="{x0 + panel_w / 2:.1f}" y="{y0 - 16}" text-anchor="middle">{TARGET_LABELS[target]}</text>')
        for tick in range(0, 6):
            value = y_max * tick / 5
            y = y0 + plot_h - (value / y_max) * plot_h
            elements.append(f'<line class="grid" x1="{x0}" y1="{y:.1f}" x2="{x0 + panel_w}" y2="{y:.1f}"/>')
            elements.append(f'<text class="tick" x="{x0 - 8}" y="{y + 4:.1f}" text-anchor="end">{value:.2g}</text>')
        cluster_w = panel_w / len(CONDITION_ORDER)
        for index, condition in enumerate(CONDITION_ORDER):
            values = panel[panel["condition"] == condition][metric].dropna().astype(float)
            if values.empty:
                continue
            q1, med, q3 = values.quantile([0.25, 0.5, 0.75])
            low, high = values.min(), values.max()
            cx = x0 + cluster_w * index + cluster_w / 2
            box_w = min(54, cluster_w * 0.5)
            y_q1 = y0 + plot_h - (q1 / y_max) * plot_h
            y_q3 = y0 + plot_h - (q3 / y_max) * plot_h
            y_med = y0 + plot_h - (med / y_max) * plot_h
            y_low = y0 + plot_h - (low / y_max) * plot_h
            y_high = y0 + plot_h - (high / y_max) * plot_h
            color = COLORS[condition]
            elements.append(f'<line x1="{cx:.1f}" y1="{y_high:.1f}" x2="{cx:.1f}" y2="{y_low:.1f}" stroke="{color}" stroke-width="2"/>')
            elements.append(f'<rect x="{cx - box_w/2:.1f}" y="{y_q3:.1f}" width="{box_w:.1f}" height="{max(1, y_q1 - y_q3):.1f}" fill="{color}" opacity="0.35" stroke="{color}"/>')
            elements.append(f'<line x1="{cx - box_w/2:.1f}" y1="{y_med:.1f}" x2="{cx + box_w/2:.1f}" y2="{y_med:.1f}" stroke="{color}" stroke-width="2.4"/>')
            elements.append(f'<text class="tick" x="{cx:.1f}" y="{y0 + plot_h + 22}" text-anchor="middle">{esc(CONDITION_LABELS[condition])}</text>')
    write_svg(path, width, height, elements)


def dataset_balance_svg(source: pd.DataFrame, path: Path) -> None:
    counts = source.groupby(["language", "text_type"]).size().reset_index(name="count")
    grouped_bar_svg(
        counts.rename(columns={"language": "target_language", "count": "value"}),
        path,
        "Dataset Balance By Source Language And Text Type",
        "value",
        "text_type",
        series_col="target_language",
        y_label="Rows per source language and text type",
    )


def build_figures(
    metrics: pd.DataFrame,
    summary: pd.DataFrame,
    text_type_summary: pd.DataFrame,
    delta_summary: pd.DataFrame,
    similarity: pd.DataFrame,
    overlap_summary: pd.DataFrame,
    source: pd.DataFrame,
    figures_dir: Path,
) -> list[str]:
    ensure_dir(figures_dir)
    created: list[str] = []

    dataset_balance_svg(source, figures_dir / "fig_01_dataset_balance.svg")
    created.append("figures/fig_01_dataset_balance.svg")

    for index, (metric, label) in enumerate(FIGURE_METRICS, start=2):
        grouped_bar_svg(
            summary,
            figures_dir / f"fig_{index:02d}_{metric}.svg",
            f"{label} By Target Language And Condition",
            f"{metric}_mean",
            "target_language",
            panel_col=None,
            y_label=label,
        )
        created.append(f"figures/fig_{index:02d}_{metric}.svg")

    heatmap_svg(delta_summary, figures_dir / "fig_08_delta_heatmap_vs_human.svg", "Machine Conditions Compared With Human")
    created.append("figures/fig_08_delta_heatmap_vs_human.svg")

    grouped_bar_svg(
        text_type_summary,
        figures_dir / "fig_09_sentence_length_by_text_type.svg",
        "Sentence Length By Text Type",
        "mean_sentence_length_mean",
        "text_type",
        panel_col="target_language",
        y_label="Mean tokens per sentence",
    )
    created.append("figures/fig_09_sentence_length_by_text_type.svg")

    paragraph = text_type_summary[text_type_summary["text_type"] == "paragraph"]
    grouped_bar_svg(
        paragraph,
        figures_dir / "fig_10_paragraph_entropy.svg",
        "Paragraph Units: Entropy By Condition",
        "token_entropy_mean",
        "target_language",
        panel_col=None,
        y_label="Mean token entropy for paragraph units",
    )
    created.append("figures/fig_10_paragraph_entropy.svg")

    similarity_summary = similarity.groupby(["target_language", "condition"], as_index=False)["overall_distance_to_human"].mean()
    grouped_bar_svg(
        similarity_summary,
        figures_dir / "fig_11_distance_to_human.svg",
        "Average Distance To Human Style Baseline",
        "overall_distance_to_human",
        "target_language",
        panel_col=None,
        y_label="Lower means closer to human across style metrics",
    )
    created.append("figures/fig_11_distance_to_human.svg")

    scatter_svg(
        metrics,
        figures_dir / "fig_12_entropy_vs_repetition.svg",
        "Entropy And Repetition Relationship",
        "token_entropy",
        "repeated_bigram_rate",
        "Token entropy",
        "Repeated bigram rate",
    )
    created.append("figures/fig_12_entropy_vs_repetition.svg")

    scatter_svg(
        metrics,
        figures_dir / "fig_13_length_vs_lexical_richness.svg",
        "Length And Lexical Richness Relationship",
        "token_count",
        "mattr_50",
        "Token count",
        "MATTR-50",
    )
    created.append("figures/fig_13_length_vs_lexical_richness.svg")

    boxplot_svg(metrics, figures_dir / "fig_14_token_count_distribution.svg", "Token Count Distribution", "token_count", "Token count")
    created.append("figures/fig_14_token_count_distribution.svg")

    boxplot_svg(metrics, figures_dir / "fig_15_entropy_distribution.svg", "Entropy Distribution", "token_entropy", "Token entropy")
    created.append("figures/fig_15_entropy_distribution.svg")

    overlap_by_target = overlap_summary.groupby(["target_language", "condition"], as_index=False).agg(
        exact_match_rate=("exact_match_rate", "mean")
    )
    grouped_bar_svg(
        overlap_by_target,
        figures_dir / "fig_16_human_machine_overlap.svg",
        "Exact Text Overlap With Human Translation",
        "exact_match_rate",
        "target_language",
        panel_col=None,
        y_label="Exact match rate with human translation",
    )
    created.append("figures/fig_16_human_machine_overlap.svg")
    return created


def summarize_for_report(summary: pd.DataFrame, tests: pd.DataFrame, similarity: pd.DataFrame) -> list[str]:
    lines: list[str] = []
    for target in ["ar", "en"]:
        label = TARGET_LABELS[target]
        sub = summary[summary["target_language"] == target]
        lines.append(f"### {label}")
        for metric, description in [
            ("mean_sentence_length_mean", "sentence length"),
            ("token_entropy_mean", "entropy"),
            ("mattr_50_mean", "lexical richness"),
            ("repeated_bigram_rate_mean", "bigram repetition"),
            ("token_ratio_to_source_mean", "source-length ratio"),
        ]:
            high = sub.loc[sub[metric].idxmax()]
            low = sub.loc[sub[metric].idxmin()]
            lines.append(
                f"- Highest {description}: `{CONDITION_LABELS[high['condition']]}` ({high[metric]:.4f}); "
                f"lowest: `{CONDITION_LABELS[low['condition']]}` ({low[metric]:.4f})."
            )
        sim = similarity[similarity["target_language"] == target]
        closest = sim.groupby("condition")["overall_distance_to_human"].mean().sort_values().head(1)
        if not closest.empty:
            lines.append(
                f"- Closest machine condition to human by combined style distance: "
                f"`{CONDITION_LABELS[closest.index[0]]}` ({closest.iloc[0]:.4f}; lower is closer)."
            )
        lines.append("")
    important = tests[
        (tests["text_type"] == "paragraph")
        & (tests["metric"].isin(["token_count", "token_entropy", "mattr_50", "repeated_bigram_rate"]))
    ]
    lines.append("### Paragraph Units")
    for _, row in important.sort_values(["target_language", "metric", "condition"]).iterrows():
        lines.append(
            f"- `{TARGET_LABELS[row['target_language']]}` / `{CONDITION_LABELS[row['condition']]}` / `{row['metric']}`: "
            f"mean delta vs human {row['mean_delta']}, effect size dz {row['cohen_dz']}."
        )
    return lines


def write_report(
    path: Path,
    figures: list[str],
    summary: pd.DataFrame,
    tests: pd.DataFrame,
    similarity: pd.DataFrame,
    examples: pd.DataFrame,
    overlap_summary: pd.DataFrame,
) -> None:
    overlap_overall = (
        overlap_summary.groupby("condition")
        .apply(
            lambda group: pd.Series(
                {
                    "exact_match_count": int((group["exact_match_count"]).sum()),
                    "n": int(group["n"].sum()),
                    "exact_match_rate": round4(group["exact_match_count"].sum() / group["n"].sum()),
                    "mean_token_jaccard": round4(np.average(group["mean_token_jaccard"], weights=group["n"])),
                }
            ),
            include_groups=False,
        )
        .reset_index()
    )
    lines = [
        "# Advanced Translation Style Analysis",
        "",
        "This report extends the basic style analysis with richer descriptive statistics, paired machine-vs-human comparisons, model-distance scores, topic/text-type summaries, qualitative examples, and SVG figures.",
        "",
        "## Generated Figures",
        "",
    ]
    for figure in figures:
        lines.append(f"![{Path(figure).stem}]({figure})")
        lines.append("")
    lines.extend(
        [
            "## Quantitative Findings",
            "",
            *summarize_for_report(summary, tests, similarity),
            "## Human-Machine Overlap Audit",
            "",
            "This audit checks whether final human translations are identical or very similar to machine outputs. This matters because high overlap reduces the interpretability of stylistic-distance comparisons.",
            "",
            "| condition | exact matches | n | exact match rate | mean token Jaccard |",
            "| --- | --- | --- | --- | --- |",
            *[
                f"| {CONDITION_LABELS.get(row['condition'], row['condition'])} | {int(row['exact_match_count'])} | {int(row['n'])} | {row['exact_match_rate']} | {row['mean_token_jaccard']} |"
                for _, row in overlap_overall.iterrows()
            ],
            "",
            "If high overlap is expected because machine drafts were manually reviewed and accepted, document that workflow clearly in the methodology. If the human condition must represent fully independent human translation, any identical rows should be re-reviewed or retranslated.",
            "",
            "## Qualitative Analysis",
            "",
            f"`extreme_style_examples.csv` contains {len(examples)} rows for close reading. These rows were selected because they show the strongest compression, expansion, entropy shifts, repetition increases, lexical-richness decreases, or sentence-length changes relative to the human translation.",
            "",
            "A useful qualitative coding scheme is:",
            "",
            "- `accurate_concision`: shorter but meaning-preserving.",
            "- `oversimplification`: shorter with lost nuance, weaker register, or omitted emphasis.",
            "- `redundancy`: unnecessary wording, repeated phrasing, or inflated sentence structure.",
            "- `literalism`: source-like structure that feels unnatural in the target language.",
            "- `register_shift`: news tone becomes too casual, too formal, or too explanatory.",
            "- `entity_or_number_risk`: named entities, dates, or numbers need checking.",
            "",
            "## Method Notes",
            "",
            "- Comparisons are safest within the same target language because Arabic and English tokenization differ.",
            "- Machine-vs-human deltas are paired by item ID, so each machine output is compared with the human translation for the same source text.",
            "- Approximate p-values use a normal approximation over paired deltas. Treat them as screening signals, not a substitute for expert qualitative interpretation.",
            "- SVG figures are generated without external plotting libraries, making the analysis reproducible in the current lightweight environment.",
            "",
            "## Output Tables",
            "",
            "- `advanced_descriptive_stats.csv`",
            "- `advanced_paired_tests_vs_human.csv`",
            "- `model_similarity_scores.csv`",
            "- `topic_style_summary.csv`",
            "- `paragraph_style_summary.csv`",
            "- `feature_correlations_by_condition.csv`",
            "- `model_rankings_by_metric.csv`",
            "- `extreme_style_examples.csv`",
            "- `human_machine_overlap_audit.csv`",
            "- `human_machine_overlap_summary.csv`",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    analysis_dir = Path(args.analysis_dir)
    output_dir = Path(args.output_dir) if args.output_dir else analysis_dir / "advanced"
    figures_dir = output_dir / "figures"
    ensure_dir(output_dir)

    metrics = read_csv(analysis_dir / "style_metrics_long.csv")
    delta = read_csv(analysis_dir / "pairwise_deltas_vs_human.csv")
    merged = read_csv(analysis_dir / "translation_style_merged.csv")
    summary = read_csv(analysis_dir / "style_summary_by_condition.csv")
    text_type_summary = read_csv(analysis_dir / "style_summary_by_text_type.csv")
    source = read_csv(Path(args.source))

    stats = descriptive_stats(metrics)
    tests = paired_tests(delta)
    similarity = model_similarity(metrics)
    topics = topic_summary(metrics)
    paragraphs = paragraph_summary(metrics, tests)
    correlations = metric_correlations(metrics)
    rankings = model_rankings(summary)
    examples = extreme_examples(delta, merged)
    overlap_detail, overlap_summary = overlap_audit(merged)

    write_df(stats, output_dir / "advanced_descriptive_stats.csv")
    write_df(tests, output_dir / "advanced_paired_tests_vs_human.csv")
    write_df(similarity, output_dir / "model_similarity_scores.csv")
    write_df(topics, output_dir / "topic_style_summary.csv")
    write_df(paragraphs, output_dir / "paragraph_style_summary.csv")
    write_df(correlations, output_dir / "feature_correlations_by_condition.csv")
    write_df(rankings, output_dir / "model_rankings_by_metric.csv")
    write_df(examples, output_dir / "extreme_style_examples.csv")
    write_df(overlap_detail, output_dir / "human_machine_overlap_audit.csv")
    write_df(overlap_summary, output_dir / "human_machine_overlap_summary.csv")

    # Reuse the existing pairwise table for the figure-friendly aggregate.
    delta_summary = pd.read_csv(analysis_dir / "pairwise_deltas_vs_human.csv", encoding="utf-8-sig")
    aggregate_rows = []
    for (target, condition), group in delta_summary.groupby(["target_language", "condition"], sort=True):
        row = {"target_language": target, "condition": condition}
        for metric in [
            "token_count",
            "mean_sentence_length",
            "token_entropy",
            "mattr_50",
            "repeated_bigram_rate",
        ]:
            ratio_col = f"{metric}_ratio_vs_human"
            delta_col = f"{metric}_delta_vs_human"
            if ratio_col in group:
                row[f"{metric}_ratio_vs_human_mean"] = round4(pd.to_numeric(group[ratio_col], errors="coerce").mean())
            if delta_col in group:
                row[f"{metric}_delta_vs_human_mean"] = round4(pd.to_numeric(group[delta_col], errors="coerce").mean())
        aggregate_rows.append(row)
    aggregate = pd.DataFrame(aggregate_rows)
    figures = build_figures(metrics, summary, text_type_summary, aggregate, similarity, overlap_summary, source, figures_dir)
    write_report(output_dir / "advanced_style_report.md", figures, summary, tests, similarity, examples, overlap_summary)

    print(f"Wrote rich analysis outputs to {output_dir}")
    print(f"Generated {len(figures)} SVG figures and {10} advanced tables.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
