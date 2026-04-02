from __future__ import annotations

import argparse
import csv
import hashlib
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from quote_library import build_candidate, build_counts, normalize_identifier, read_jsonl, write_jsonl

DOMAIN_QUOTAS = {
    "science": 26,
    "engineering": 22,
    "governance": 26,
    "art-thought": 22,
}

MAX_QUOTES_PER_AUTHOR = 2
MAX_QUOTES_PER_SOURCE = 2
MIN_APPROVED_LIBRARY_SCORE = 0.28
MIN_APPROVED_BREVITY_SCORE = 0.25
MIN_APPROVED_CLARITY_SCORE = 0.70


def scaled_domain_quotas(target_size: int) -> dict[str, int]:
    if target_size <= 0:
        return {domain: 0 for domain in DOMAIN_QUOTAS}

    base_total = sum(DOMAIN_QUOTAS.values())
    raw_targets = {
        domain: (target_size * quota) / base_total for domain, quota in DOMAIN_QUOTAS.items()
    }
    quotas = {domain: int(raw_targets[domain]) for domain in DOMAIN_QUOTAS}
    assigned = sum(quotas.values())

    if assigned < target_size:
        by_remainder = sorted(
            DOMAIN_QUOTAS,
            key=lambda domain: (raw_targets[domain] - quotas[domain]),
            reverse=True,
        )
        index = 0
        while assigned < target_size:
            domain = by_remainder[index % len(by_remainder)]
            quotas[domain] += 1
            assigned += 1
            index += 1
    return quotas


def _author_key(author_display: str, author_normalized: str = "") -> str:
    if author_normalized and author_normalized != "unknown":
        return author_normalized
    normalized = normalize_identifier(author_display)
    if normalized != "unknown":
        return normalized
    digest = hashlib.sha1(author_display.encode("utf-8")).hexdigest()[:10]
    return f"cjk-{digest}"


def _record_key(record: dict[str, Any]) -> tuple[str, str]:
    author = record.get("author", {})
    author_display = author.get("display", "")
    author_normalized = author.get("normalized", "")
    return (
        record.get("quote_original", "").strip().lower(),
        _author_key(author_display, author_normalized),
    )


def merge_existing_enrichments(
    approved_candidates: list[dict[str, Any]],
    existing_records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not existing_records:
        return approved_candidates

    existing_by_key = {_record_key(record): record for record in existing_records}
    merged: list[dict[str, Any]] = []
    merged_keys: set[tuple[str, str]] = set()

    for candidate in approved_candidates:
        key = _record_key(candidate)
        existing = existing_by_key.get(key)
        if existing:
            candidate.setdefault("quote_display", {})
            for lang, text in existing.get("quote_display", {}).items():
                if text and not candidate["quote_display"].get(lang):
                    candidate["quote_display"][lang] = text
        merged.append(candidate)
        merged_keys.add(key)

    # Preserve imported civ records so rebuilds do not wipe them.
    preserved_civ = [
        record
        for record in existing_records
        if str(record.get("id", "")).startswith("q_civ_")
    ]
    preserved_civ.sort(key=lambda record: record.get("id", ""))
    for record in preserved_civ:
        key = _record_key(record)
        if key in merged_keys:
            continue
        merged.append(record)
        merged_keys.add(key)

    return merged


def load_rows(source_csv: Path) -> list[dict[str, str]]:
    with source_csv.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def build_raw_candidates(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    author_counts, source_counts = build_counts(rows)
    candidates: list[dict[str, Any]] = []
    for row in rows:
        candidate = build_candidate(row, author_counts, source_counts)
        if candidate is None:
            continue
        candidates.append(candidate)
    candidates.sort(
        key=lambda record: (
            record["curation"]["score"],
            record["retrieval"]["library_score"],
            record["retrieval"]["clarity_score"],
        ),
        reverse=True,
    )
    for index, candidate in enumerate(candidates, start=1):
        domain = candidate["classification"]["era_domains"][0]
        mode = candidate["classification"]["completion_modes"][0]
        candidate["id"] = f"raw_{domain}_{mode}_{index:04d}"
    return candidates


def select_approved_candidates(
    raw_candidates: list[dict[str, Any]],
    target_size: int,
) -> list[dict[str, Any]]:
    by_domain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for candidate in raw_candidates:
        by_domain[candidate["classification"]["era_domains"][0]].append(candidate)

    approved: list[dict[str, Any]] = []
    author_usage: Counter[str] = Counter()
    source_usage: Counter[str] = Counter()
    seen_quotes: set[tuple[str, str]] = set()

    def maybe_take(candidate: dict[str, Any]) -> bool:
        author = candidate["author"]["normalized"]
        source = candidate["source"]["title"]
        quote_key = (candidate["quote_original"].lower(), author)
        if quote_key in seen_quotes:
            return False
        if author_usage[author] >= MAX_QUOTES_PER_AUTHOR:
            return False
        if source_usage[source] >= MAX_QUOTES_PER_SOURCE:
            return False
        if candidate["retrieval"]["library_score"] < MIN_APPROVED_LIBRARY_SCORE:
            return False
        if candidate["retrieval"]["brevity_score"] < MIN_APPROVED_BREVITY_SCORE:
            return False
        if candidate["retrieval"]["clarity_score"] < MIN_APPROVED_CLARITY_SCORE:
            return False
        approved.append(candidate)
        author_usage[author] += 1
        source_usage[source] += 1
        seen_quotes.add(quote_key)
        return True

    for domain, quota in scaled_domain_quotas(target_size).items():
        count = 0
        for candidate in by_domain.get(domain, []):
            if maybe_take(candidate):
                count += 1
            if count >= quota:
                break

    if len(approved) < target_size:
        for candidate in raw_candidates:
            if len(approved) >= target_size:
                break
            maybe_take(candidate)

    approved.sort(
        key=lambda record: (
            record["classification"]["era_domains"][0],
            record["classification"]["completion_modes"][0],
            -record["curation"]["score"],
        )
    )

    domain_indexes: Counter[str] = Counter()
    for candidate in approved:
        candidate["provenance"]["review_status"] = "approved"
        domain = candidate["classification"]["era_domains"][0]
        mode = candidate["classification"]["completion_modes"][0]
        domain_indexes[f"{domain}:{mode}"] += 1
        candidate["id"] = f"q_{domain}_{mode}_{domain_indexes[f'{domain}:{mode}']:03d}"
    return approved


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build curated quote libraries.")
    parser.add_argument(
        "--source",
        default="quotes.csv",
        help="Source CSV file containing quote, author, and category columns.",
    )
    parser.add_argument(
        "--raw-input",
        default="",
        help="Existing raw_candidates JSONL path. If provided, skip rebuilding from CSV.",
    )
    parser.add_argument(
        "--raw-output",
        default="assets/quotes/raw_candidates.jsonl",
        help="Output path for normalized raw candidates.",
    )
    parser.add_argument(
        "--approved-output",
        default="assets/quotes/approved_quotes.jsonl",
        help="Output path for approved runtime quotes.",
    )
    parser.add_argument(
        "--target-size",
        default=96,
        type=int,
        help="Preferred number of approved quotes to emit.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    raw_input_path = Path(args.raw_input) if args.raw_input else None
    raw_output_path = Path(args.raw_output)

    if raw_input_path:
        raw_candidates = read_jsonl(raw_input_path)
    elif raw_output_path.exists():
        raw_candidates = read_jsonl(raw_output_path)
    else:
        rows = load_rows(Path(args.source))
        raw_candidates = build_raw_candidates(rows)
        write_jsonl(args.raw_output, raw_candidates)

    existing_approved: list[dict[str, Any]] = []
    approved_output_path = Path(args.approved_output)
    if approved_output_path.exists():
        existing_approved = read_jsonl(approved_output_path)

    approved_candidates = select_approved_candidates(raw_candidates, target_size=args.target_size)
    approved_candidates = merge_existing_enrichments(approved_candidates, existing_approved)
    write_jsonl(args.approved_output, approved_candidates)

    domain_counts: Counter[str] = Counter(
        candidate["classification"]["era_domains"][0] for candidate in approved_candidates
    )
    print(f"raw_candidates={len(raw_candidates)}")
    print(f"approved_quotes={len(approved_candidates)}")
    for domain in sorted(domain_counts):
        print(f"{domain}={domain_counts[domain]}")


if __name__ == "__main__":
    main()
