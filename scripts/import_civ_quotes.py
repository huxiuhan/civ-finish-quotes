from __future__ import annotations

import argparse
import hashlib
import re
from collections import Counter
from pathlib import Path
from typing import Any

from quote_library import (
    DOMAIN_DEFAULT_MODES,
    DOMAIN_TASK_HINTS,
    calculate_brevity_score,
    calculate_clarity_score,
    normalize_identifier,
    read_jsonl,
    write_jsonl,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import Civilization quote markdown into approved library.")
    parser.add_argument("--approved", default="assets/quotes/approved_quotes.jsonl")
    parser.add_argument("--civ-cn", default="civ-cn-quotes.md")
    parser.add_argument("--civ6", default="civ6-quotes.md")
    return parser.parse_args()


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def _has_latin(text: str) -> bool:
    return bool(re.search(r"[A-Za-z]", text))


def _clean_line(text: str) -> str:
    text = text.replace("[NEWLINE]", " ")
    text = re.sub(r"｛[^｝]*｝", "", text)
    text = re.sub(r"\{[^}]*\}", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text.strip("“”\"'")


def parse_civ_cn(path: str | Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = _clean_line(raw)
        if not line or not line.startswith("［"):
            continue
        match = re.match(r"^［(?P<tag>[^］]+)］(?P<body>.+)$", line)
        if not match:
            continue
        tag = match.group("tag").strip()
        body = match.group("body").strip()
        if "——" not in body:
            continue
        quote_zh, author = body.rsplit("——", 1)
        quote_zh = _clean_line(quote_zh)
        author = _clean_line(author)
        if len(quote_zh) < 8 or not author:
            continue
        rows.append(
            {
                "tag": tag,
                "quote_en": "",
                "quote_zh": quote_zh,
                "author": author,
                "source_file": "civ-cn-quotes.md",
            }
        )
    return rows


def _parse_english_line(line: str) -> tuple[str, str]:
    line = _clean_line(line)
    patterns = [
        r'^[“"](?P<quote>.+?)[”"]\s*[–-]\s*(?P<author>.+)$',
        r"^(?P<quote>.+?)\s*[–-]\s*(?P<author>[A-Za-z][A-Za-z0-9\.\-'’ ]+)$",
        r"^(?P<quote>.+?[.!?])\s+(?P<author>[A-Z][A-Za-z0-9\.\-'’ ]+)$",
    ]
    for pattern in patterns:
        match = re.match(pattern, line)
        if match:
            return _clean_line(match.group("quote")), _clean_line(match.group("author"))
    return line, ""


def _parse_zh_line(line: str) -> tuple[str, str]:
    line = _clean_line(line)
    if "——" in line:
        quote, author = line.rsplit("——", 1)
        return _clean_line(quote), _clean_line(author)
    match = re.match(r"^(?P<quote>.+?[。！？])\s*(?P<author>[\u4e00-\u9fffA-Za-z·\.\- ]{2,})$", line)
    if match:
        return _clean_line(match.group("quote")), _clean_line(match.group("author"))
    return line, ""


def parse_civ6(path: str | Path) -> list[dict[str, str]]:
    lines = [_clean_line(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    rows: list[dict[str, str]] = []
    index = 0
    while index < len(lines):
        current = lines[index]
        if not current or current.startswith("【"):
            index += 1
            continue
        if _has_latin(current) and index + 1 < len(lines) and _has_cjk(lines[index + 1]):
            quote_en, author_en = _parse_english_line(current)
            quote_zh, author_zh = _parse_zh_line(lines[index + 1])
            author = author_en or author_zh
            if len(quote_en) >= 12 and len(quote_zh) >= 6 and author:
                rows.append(
                    {
                        "tag": "",
                        "quote_en": quote_en,
                        "quote_zh": quote_zh,
                        "author": author,
                        "source_file": "civ6-quotes.md",
                    }
                )
            index += 2
            continue
        index += 1
    return rows


def infer_domain(tag: str, quote_en: str, quote_zh: str) -> str:
    blob = f"{tag} {quote_en.lower()} {quote_zh}"
    if any(keyword in blob for keyword in ("政府", "法律", "正义", "自由", "秩序", "government", "justice", "freedom", "law", "state", "nation")):
        return "governance"
    if any(keyword in blob for keyword in ("科学", "数学", "教育", "研究", "science", "mathematics", "education", "theory", "knowledge")):
        return "science"
    if any(keyword in blob for keyword in ("书写", "诗", "艺术", "音乐", "writing", "poetry", "art", "music", "literature", "philosophy")):
        return "art-thought"
    return "engineering"


def infer_subdomain(tag: str, domain: str) -> str:
    if not tag:
        return domain
    sub = normalize_identifier(tag).replace("-", " ")
    return sub or domain


def infer_tone(domain: str) -> list[str]:
    tone = ["ceremonial"]
    if domain == "engineering":
        tone.append("constructive")
    if domain == "science":
        tone.append("reflective")
    if domain == "governance":
        tone.append("civic")
    if domain == "art-thought":
        tone.append("expressive")
    return tone


def quote_key(text: str, author: str) -> tuple[str, str]:
    compact = re.sub(r"\W+", "", text.lower())
    return compact, normalized_author(author)


def normalized_author(author: str) -> str:
    normalized = normalize_identifier(author)
    if normalized != "unknown":
        return normalized
    digest = hashlib.sha1(author.encode("utf-8")).hexdigest()[:10]
    return f"cjk-{digest}"


def next_civ_id(existing_ids: set[str], domain: str, mode: str, counters: Counter[str]) -> str:
    key = f"{domain}:{mode}"
    while True:
        counters[key] += 1
        candidate = f"q_civ_{domain}_{mode}_{counters[key]:03d}"
        if candidate not in existing_ids:
            existing_ids.add(candidate)
            return candidate


def main() -> None:
    args = parse_args()
    approved = read_jsonl(args.approved)

    civ6_rows = parse_civ6(args.civ6)
    civ_cn_rows = parse_civ_cn(args.civ_cn)
    civ_rows = civ_cn_rows + civ6_rows
    zh_to_en = {row["quote_zh"]: row["quote_en"] for row in civ6_rows if row["quote_zh"] and row["quote_en"]}
    existing_ids = {row["id"] for row in approved}
    existing_key_to_index: dict[tuple[str, str], int] = {}
    for idx, row in enumerate(approved):
        existing_key_to_index[
            quote_key(row.get("quote_original", ""), row.get("author", {}).get("display", ""))
        ] = idx
    id_counters: Counter[str] = Counter()
    for row_id in existing_ids:
        match = re.match(r"^q_civ_([a-z\-]+)_([a-z\-]+)_(\d+)$", row_id)
        if not match:
            continue
        domain, mode, number = match.groups()
        id_counters[f"{domain}:{mode}"] = max(id_counters[f"{domain}:{mode}"], int(number))

    added = 0
    enriched = 0
    for row in civ_rows:
        author = row["author"].strip()
        quote_en = row["quote_en"].strip() or zh_to_en.get(row["quote_zh"].strip(), "")
        quote_zh = row["quote_zh"].strip()
        original = quote_en or quote_zh
        if not author or not original:
            continue
        key = quote_key(original, author)
        if key in existing_key_to_index:
            idx = existing_key_to_index[key]
            target = approved[idx]
            target.setdefault("quote_display", {})
            target.setdefault("author", {})
            if target["author"].get("display"):
                target["author"]["normalized"] = normalized_author(target["author"]["display"])
            if quote_zh and not target["quote_display"].get("zh-CN"):
                target["quote_display"]["zh-CN"] = quote_zh
                enriched += 1
            continue

        domain = infer_domain(row["tag"], quote_en, quote_zh)
        mode = DOMAIN_DEFAULT_MODES[domain]
        subdomain = infer_subdomain(row["tag"], domain)
        brevity = calculate_brevity_score(original)
        clarity = calculate_clarity_score(original)
        record = {
            "id": next_civ_id(existing_ids, domain, mode, id_counters),
            "quote_original": original,
            "quote_display": {
                **({"en": quote_en} if quote_en else {}),
                **({"zh-CN": quote_zh} if quote_zh else {}),
            },
            "author": {
                "display": author,
                "normalized": normalized_author(author),
            },
            "source": {
                "title": "Civilization Series Quotes",
                "container": row["source_file"],
                "year": None,
                "detail": row["tag"],
                "kind": "game-quote",
            },
            "provenance": {
                "source_tier": "secondary",
                "source_note": f"Imported from {row['source_file']}.",
                "collected_from": row["source_file"],
                "review_status": "approved",
            },
            "classification": {
                "era_domains": [domain],
                "completion_modes": [mode],
                "subdomains": [subdomain],
                "tone": infer_tone(domain),
                "keywords": [subdomain, domain, mode],
            },
            "retrieval": {
                "task_fit_hints": DOMAIN_TASK_HINTS[domain][:4] + [normalize_identifier(subdomain)],
                "brevity_score": brevity,
                "clarity_score": clarity,
                "library_score": 0.9,
            },
            "constraints": {
                "min_task_size": "medium",
                "avoid_for": ["bugfix-trivial", "chat-smalltalk"],
            },
            "curation": {
                "score": 18.0,
                "author_frequency": 1,
                "source_frequency": 1,
                "weak_signal_count": 0,
                "domain_scores": {d: (8 if d == domain else 0) for d in DOMAIN_DEFAULT_MODES},
                "source_row": {"category": row["tag"]},
            },
        }

        if "zh-CN" not in record["quote_display"] and _has_cjk(quote_zh):
            record["quote_display"]["zh-CN"] = quote_zh

        approved.append(record)
        existing_key_to_index[key] = len(approved) - 1
        added += 1

    write_jsonl(args.approved, approved)
    print(f"imported={len(civ_rows)}")
    print(f"added={added}")
    print(f"enriched={enriched}")
    print(f"approved_total={len(approved)}")


if __name__ == "__main__":
    main()
