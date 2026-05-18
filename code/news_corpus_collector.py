#!/usr/bin/env python3
"""
Semi-automatic news corpus collector for translation-style research.

What it does:
- Reads a JSON config with English and Arabic RSS feeds.
- Downloads recent articles from those feeds.
- Extracts main article text.
- Verifies language.
- Splits text into candidate short sentences, long sentences, and short paragraphs.
- Exports a CSV for manual review and final selection.

Why this is useful:
- It automates the slow part (finding and extracting candidates).
- It still expects manual validation, which is important for style research.

Example:
    python news_corpus_collector.py \
        --feeds-json feeds_template.json \
        --output-csv candidates.csv \
        --per-language-target 300

Dependencies:
    pip install feedparser requests trafilatura langdetect pandas

Notes:
- Respect each site's robots.txt and terms of use.
- Use this to collect *candidates*, then manually curate the final 250 items.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import random
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import feedparser
import pandas as pd
import requests
import trafilatura
from langdetect import DetectorFactory, LangDetectException, detect


DetectorFactory.seed = 0
USER_AGENT = "StyGenAI-CorpusCollector/1.0 (+academic research use)"
REQUEST_TIMEOUT = 20
DEFAULT_MIN_SENT_WORDS = 8
DEFAULT_SHORT_MAX = 15
DEFAULT_LONG_MIN = 20
DEFAULT_LONG_MAX = 35
DEFAULT_PARA_MIN = 25
DEFAULT_PARA_MAX = 90
DEFAULT_PARA_SENT_MIN = 1
DEFAULT_PARA_SENT_MAX = 4
DEFAULT_DAYS_BACK = 365

EN_LANGS = {"en"}
AR_LANGS = {"ar"}

COLUMN_ORDER = [
    "candidate_id",
    "source_language",
    "translation_direction",
    "candidate_type",
    "topic",
    "source_outlet",
    "feed_url",
    "article_url",
    "article_title",
    "published",
    "text",
    "word_count",
    "sentence_count",
    "detected_language",
    "quality_flags",
    "needs_manual_review",
]


@dataclass
class FeedSpec:
    language: str
    topic: str
    name: str
    rss_url: str


@dataclass
class Article:
    language: str
    topic: str
    source_name: str
    feed_url: str
    article_url: str
    title: str
    published: Optional[str]
    extracted_text: str
    detected_language: Optional[str]


@dataclass
class Candidate:
    candidate_id: str
    source_language: str
    translation_direction: str
    candidate_type: str
    topic: str
    source_outlet: str
    feed_url: str
    article_url: str
    article_title: str
    published: Optional[str]
    text: str
    word_count: int
    sentence_count: int
    detected_language: Optional[str]
    quality_flags: str
    needs_manual_review: bool = True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect candidate news translation units.")
    parser.add_argument("--feeds-json", required=True, help="Path to feed config JSON.")
    parser.add_argument("--output-csv", required=True, help="Output CSV path.")
    parser.add_argument(
        "--per-language-target",
        type=int,
        default=300,
        help="How many candidates to aim for per language before manual curation.",
    )
    parser.add_argument(
        "--max-articles-per-feed",
        type=int,
        default=25,
        help="Maximum RSS entries to inspect per feed.",
    )
    parser.add_argument(
        "--days-back",
        type=int,
        default=DEFAULT_DAYS_BACK,
        help="Only keep articles newer than this many days if a date is available.",
    )
    parser.add_argument(
        "--sleep-seconds",
        type=float,
        default=0.5,
        help="Delay between article requests.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed used when downsampling candidates.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level.",
    )
    return parser.parse_args()


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%H:%M:%S",
    )


def load_feed_specs(path: str) -> List[FeedSpec]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    feeds: List[FeedSpec] = []
    for language, topics in data.items():
        if language not in {"en", "ar"}:
            raise ValueError(f"Unsupported language key in config: {language}")
        if not isinstance(topics, dict):
            raise ValueError(f"Expected topic mapping for language '{language}'.")

        for topic, source_list in topics.items():
            if not isinstance(source_list, list):
                raise ValueError(f"Expected a list of feeds for topic '{topic}'.")
            for item in source_list:
                feeds.append(
                    FeedSpec(
                        language=language,
                        topic=topic,
                        name=item["name"],
                        rss_url=item["rss_url"],
                    )
                )
    return feeds


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    return session


def parse_date(entry: Any) -> Optional[datetime]:
    struct_time = None
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        struct_time = getattr(entry, key, None)
        if struct_time:
            break
    if not struct_time:
        return None
    try:
        return datetime(*struct_time[:6], tzinfo=timezone.utc)
    except Exception:
        return None


def is_recent_enough(dt: Optional[datetime], days_back: int) -> bool:
    if dt is None:
        return True
    age = datetime.now(timezone.utc) - dt
    return age.days <= days_back


def fetch_article_text(session: requests.Session, url: str) -> Optional[str]:
    try:
        response = session.get(url, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except Exception as e:
        logging.debug("Failed to fetch %s: %s", url, e)
        return None

    downloaded = trafilatura.extract(
        response.text,
        include_comments=False,
        include_tables=False,
        favor_recall=True,
        no_fallback=False,
        output_format="txt",
    )
    if not downloaded:
        return None
    return clean_text(downloaded)


def clean_text(text: str) -> str:
    # Normalize whitespace while preserving paragraph boundaries.
    text = text.replace("\u00a0", " ")
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    lines = [line.strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    return "\n\n".join(lines).strip()


def split_paragraphs(text: str) -> List[str]:
    return [para.strip() for para in re.split(r"\n{2,}", text) if para.strip()]


def detect_language_safe(text: str) -> Optional[str]:
    try:
        return detect(text)
    except LangDetectException:
        return None


def looks_like_target_language(detected: Optional[str], expected: str) -> bool:
    if not detected:
        return False
    if expected == "en":
        return detected in EN_LANGS
    if expected == "ar":
        return detected in AR_LANGS
    return False


def split_sentences(text: str, language: str) -> List[str]:
    # Works reasonably for English and Arabic news prose.
    # Manual review is still required.
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []

    # Protect common abbreviations in English.
    if language == "en":
        abbreviations = ["Mr.", "Ms.", "Mrs.", "Dr.", "Prof.", "U.S.", "U.K.", "St.", "No."]
        for i, abbr in enumerate(abbreviations):
            text = text.replace(abbr, abbr.replace(".", f"<DOT{i}>"))

    pieces = re.split(r"(?<=[.!?؟])\s+(?=[\"'“”‘’(\[]?[A-Za-z0-9\u0600-\u06FF])", text)
    sentences = []
    for sent in pieces:
        sent = sent.strip(" \t\n\"'“”‘’")
        if not sent:
            continue
        if language == "en":
            for i, abbr in enumerate(["Mr.", "Ms.", "Mrs.", "Dr.", "Prof.", "U.S.", "U.K.", "St.", "No."]):
                sent = sent.replace(f"<DOT{i}>", ".")
        sentences.append(sent)
    return sentences


def word_count(text: str) -> int:
    # Arabic and English friendly token approximation.
    tokens = re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)?|[\u0600-\u06FF]+", text)
    return len(tokens)


def sentence_quality_flags(text: str) -> List[str]:
    flags: List[str] = []
    if re.search(r"https?://", text):
        flags.append("contains_url")
    if len(re.findall(r"\d", text)) >= 10:
        flags.append("number_heavy")
    if text.count('"') >= 2 or text.count("“") >= 2:
        flags.append("contains_quote")
    if len(text) < 30:
        flags.append("very_short")
    if re.search(r"^[A-Z\u0600-\u06FF\d ,:;\-–—]+$", text) and "." not in text and "؟" not in text:
        flags.append("headline_like")
    return flags


def paragraph_quality_flags(text: str) -> List[str]:
    flags = sentence_quality_flags(text)
    if text.count("\n") > 0:
        flags.append("linebreaks_inside")
    return flags


def build_paragraph_candidates(text: str, language: str) -> List[str]:
    candidates: List[str] = []

    for para in split_paragraphs(text):
        sentences = split_sentences(para, language)
        sentence_count = len(sentences)
        wc = word_count(para)
        if (
            DEFAULT_PARA_MIN <= wc <= DEFAULT_PARA_MAX
            and DEFAULT_PARA_SENT_MIN <= sentence_count <= DEFAULT_PARA_SENT_MAX
        ):
            candidates.append(re.sub(r"\s+", " ", para).strip())

    # Fallback: if article extraction collapsed paragraph breaks, use nearby sentence windows.
    if candidates:
        return candidates

    sentences = split_sentences(text, language)
    n = len(sentences)
    for start in range(n):
        for size in range(max(2, DEFAULT_PARA_SENT_MIN), DEFAULT_PARA_SENT_MAX + 1):
            end = start + size
            if end > n:
                continue
            para = " ".join(sentences[start:end]).strip()
            wc = word_count(para)
            if DEFAULT_PARA_MIN <= wc <= DEFAULT_PARA_MAX:
                candidates.append(para)
    return candidates


def normalize_for_dedup(text: str) -> str:
    text = text.lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[^\w\u0600-\u06FF ]+", "", text)
    return text.strip()


def make_candidate_id(article_url: str, text: str) -> str:
    digest = hashlib.sha1(f"{article_url}||{text}".encode("utf-8")).hexdigest()[:12]
    return digest


def translation_direction(source_language: str) -> str:
    return "en_to_ar" if source_language == "en" else "ar_to_en"


def article_to_candidates(article: Article) -> List[Candidate]:
    text = article.extracted_text.strip()
    if not text:
        return []

    sentences = split_sentences(text, article.language)
    if len(sentences) < 2:
        return []

    candidates: List[Candidate] = []
    seen_texts: set[str] = set()

    for sent in sentences:
        wc = word_count(sent)
        if DEFAULT_MIN_SENT_WORDS <= wc <= DEFAULT_SHORT_MAX:
            ctype = "short_sentence"
            flags = sentence_quality_flags(sent)
        elif DEFAULT_LONG_MIN <= wc <= DEFAULT_LONG_MAX:
            ctype = "long_sentence"
            flags = sentence_quality_flags(sent)
        else:
            continue

        normalized = normalize_for_dedup(sent)
        if normalized in seen_texts:
            continue
        seen_texts.add(normalized)

        candidates.append(
            Candidate(
                candidate_id=make_candidate_id(article.article_url, sent),
                source_language=article.language,
                translation_direction=translation_direction(article.language),
                candidate_type=ctype,
                topic=article.topic,
                source_outlet=article.source_name,
                feed_url=article.feed_url,
                article_url=article.article_url,
                article_title=article.title,
                published=article.published,
                text=sent,
                word_count=wc,
                sentence_count=1,
                detected_language=article.detected_language,
                quality_flags=";".join(flags),
            )
        )

    for para in build_paragraph_candidates(text, article.language):
        normalized = normalize_for_dedup(para)
        if normalized in seen_texts:
            continue
        seen_texts.add(normalized)
        flags = paragraph_quality_flags(para)
        candidates.append(
            Candidate(
                candidate_id=make_candidate_id(article.article_url, para),
                source_language=article.language,
                translation_direction=translation_direction(article.language),
                candidate_type="short_paragraph",
                topic=article.topic,
                source_outlet=article.source_name,
                feed_url=article.feed_url,
                article_url=article.article_url,
                article_title=article.title,
                published=article.published,
                text=para,
                word_count=word_count(para),
                sentence_count=len(split_sentences(para, article.language)),
                detected_language=article.detected_language,
                quality_flags=";".join(flags),
            )
        )

    return candidates


def collect_articles(
    session: requests.Session,
    feeds: Sequence[FeedSpec],
    max_articles_per_feed: int,
    days_back: int,
    sleep_seconds: float,
) -> List[Article]:
    articles: List[Article] = []
    seen_urls: set[str] = set()

    for feed in feeds:
        logging.info("Reading feed: %s (%s, %s)", feed.name, feed.language, feed.topic)
        parsed = feedparser.parse(feed.rss_url, agent=USER_AGENT)
        if getattr(parsed, "bozo", False):
            logging.debug(
                "Feed parser warning for %s: %s",
                feed.rss_url,
                getattr(parsed, "bozo_exception", "unknown"),
            )
        entries = parsed.entries[:max_articles_per_feed]

        for entry in entries:
            url = getattr(entry, "link", None)
            if not url or url in seen_urls:
                continue

            published_dt = parse_date(entry)
            if not is_recent_enough(published_dt, days_back):
                continue

            title = getattr(entry, "title", "").strip()
            article_text = fetch_article_text(session, url)
            time.sleep(sleep_seconds)
            if not article_text:
                continue

            detected = detect_language_safe(article_text[:2000])
            if not looks_like_target_language(detected, feed.language):
                logging.debug(
                    "Skipping %s due to language mismatch. Expected=%s detected=%s",
                    url,
                    feed.language,
                    detected,
                )
                continue

            seen_urls.add(url)
            articles.append(
                Article(
                    language=feed.language,
                    topic=feed.topic,
                    source_name=feed.name,
                    feed_url=feed.rss_url,
                    article_url=url,
                    title=title,
                    published=published_dt.isoformat() if published_dt else None,
                    extracted_text=article_text,
                    detected_language=detected,
                )
            )
    return articles


def downsample_balanced(candidates: List[Candidate], per_language_target: int, seed: int) -> List[Candidate]:
    rng = random.Random(seed)

    grouped: Dict[Tuple[str, str], List[Candidate]] = {}
    for c in candidates:
        key = (c.source_language, c.candidate_type)
        grouped.setdefault(key, []).append(c)

    for items in grouped.values():
        rng.shuffle(items)

    desired_mix = {
        "short_sentence": int(round(per_language_target * (50 / 125))),
        "long_sentence": int(round(per_language_target * (50 / 125))),
        "short_paragraph": int(round(per_language_target * (25 / 125))),
    }

    selected: List[Candidate] = []
    for language in ("en", "ar"):
        language_items: List[Candidate] = []
        for ctype, count in desired_mix.items():
            pool = grouped.get((language, ctype), [])
            take = min(count, len(pool))
            language_items.extend(pool[:take])
        selected.extend(language_items)

    return selected


def deduplicate_candidates(candidates: List[Candidate]) -> List[Candidate]:
    seen_norm: set[Tuple[str, str]] = set()
    deduped: List[Candidate] = []
    for c in candidates:
        key = (c.source_language, normalize_for_dedup(c.text))
        if key in seen_norm:
            continue
        seen_norm.add(key)
        deduped.append(c)
    return deduped


def candidates_to_dataframe(candidates: Sequence[Candidate]) -> pd.DataFrame:
    rows = [c.__dict__ for c in candidates]
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=COLUMN_ORDER)

    return df[COLUMN_ORDER].sort_values(
        by=["source_language", "candidate_type", "topic", "source_outlet", "published"],
        ascending=[True, True, True, True, False],
        na_position="last",
    )


def save_csv(df: pd.DataFrame, path: str) -> None:
    df.to_csv(path, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_MINIMAL)


def print_summary(df: pd.DataFrame) -> None:
    if df.empty:
        logging.warning("No candidates were collected.")
        return

    logging.info("Collected %d candidate units.", len(df))
    print("\nSummary by language and type:")
    summary = df.groupby(["source_language", "candidate_type"]).size().reset_index(name="count")
    print(summary.to_string(index=False))

    print("\nSummary by topic:")
    topic_summary = df.groupby(["source_language", "topic"]).size().reset_index(name="count")
    print(topic_summary.to_string(index=False))


def main() -> int:
    args = parse_args()
    setup_logging(args.log_level)

    try:
        feeds = load_feed_specs(args.feeds_json)
    except Exception as e:
        logging.error("Could not load feed config: %s", e)
        return 1

    session = make_session()
    articles = collect_articles(
        session=session,
        feeds=feeds,
        max_articles_per_feed=args.max_articles_per_feed,
        days_back=args.days_back,
        sleep_seconds=args.sleep_seconds,
    )
    logging.info("Collected %d articles after filtering.", len(articles))

    all_candidates: List[Candidate] = []
    for article in articles:
        all_candidates.extend(article_to_candidates(article))

    all_candidates = deduplicate_candidates(all_candidates)
    logging.info("Generated %d candidate units before balancing.", len(all_candidates))

    selected = downsample_balanced(
        candidates=all_candidates,
        per_language_target=args.per_language_target,
        seed=args.seed,
    )
    selected = deduplicate_candidates(selected)

    df = candidates_to_dataframe(selected)
    save_csv(df, args.output_csv)
    print_summary(df)

    logging.info("Saved CSV to %s", args.output_csv)
    logging.info("Next step: manually review and select the final 125 English + 125 Arabic items.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
