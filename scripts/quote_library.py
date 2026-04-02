from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

ALLOWED_DOMAINS = ("science", "engineering", "governance", "art-thought")
ALLOWED_MODES = ("breakthrough", "build", "organization", "insight")

DOMAIN_HINTS = {
    "science": {
        "science",
        "scientific",
        "knowledge",
        "truth",
        "reason",
        "mathematics",
        "education",
        "learning",
        "experiment",
        "discovery",
        "technology",
        "mind",
        "theory",
        "method",
    },
    "engineering": {
        "engineering",
        "engineer",
        "build",
        "building",
        "architecture",
        "construction",
        "craft",
        "machine",
        "machines",
        "tool",
        "tools",
        "design",
        "industry",
        "industrial",
        "system",
        "library",
        "structure",
        "maker",
    },
    "governance": {
        "government",
        "justice",
        "law",
        "order",
        "freedom",
        "power",
        "responsibility",
        "state",
        "nation",
        "leadership",
        "peace",
        "rights",
        "civic",
        "liberty",
        "democracy",
    },
    "art-thought": {
        "writing",
        "writer",
        "book",
        "books",
        "poetry",
        "poet",
        "art",
        "artists",
        "music",
        "philosophy",
        "language",
        "imagination",
        "literature",
        "essay",
        "essays",
        "story",
        "stories",
    },
}

DOMAIN_DEFAULT_MODES = {
    "science": "breakthrough",
    "engineering": "build",
    "governance": "organization",
    "art-thought": "insight",
}

DOMAIN_TASK_HINTS = {
    "science": [
        "analyze-root-cause",
        "research-topic",
        "prove-approach",
        "model-design",
        "technical-discovery",
    ],
    "engineering": [
        "build-system",
        "ship-feature",
        "refactor-foundation",
        "implement-tool",
        "stabilize-architecture",
    ],
    "governance": [
        "define-process",
        "set-policy",
        "organize-project",
        "stabilize-operations",
        "clarify-ownership",
    ],
    "art-thought": [
        "write-doc",
        "shape-story",
        "name-concept",
        "organize-knowledge",
        "distill-idea",
    ],
}

SUBDOMAIN_HINTS = {
    "science": {
        "education": {"education", "school", "teach", "teacher", "learning"},
        "mathematics": {"mathematics", "mathematician", "theorem", "proof"},
        "science": {"science", "scientific", "experiment", "laboratory", "theory"},
        "truth": {"truth", "reason", "knowledge", "fact", "reality"},
    },
    "engineering": {
        "architecture": {"architecture", "architect", "building", "structure"},
        "construction": {"build", "building", "construction", "foundation", "plan"},
        "craft": {"craft", "maker", "tool", "tools", "workmanship"},
        "systems": {"machine", "machines", "system", "design", "engineering"},
    },
    "governance": {
        "justice": {"justice", "law", "rights", "judgment", "court"},
        "leadership": {"leadership", "leader", "power", "responsibility"},
        "freedom": {"freedom", "liberty", "rights", "nation"},
        "civic-order": {"government", "order", "state", "peace", "civic"},
    },
    "art-thought": {
        "writing": {"writing", "writer", "word", "words", "language"},
        "philosophy": {"philosophy", "thought", "mind", "idea", "ideas"},
        "poetry": {"poetry", "poem", "poet", "poets"},
        "music-art": {"music", "art", "artist", "artists", "literature"},
    },
}

GENERIC_SOURCE_PATTERNS = (
    "quotes",
    "wisdom",
    "inspiration",
    "reminders",
    "pearls",
    "hand book",
    "handbook",
    "daily drive",
    "rise up",
    "smile anyway",
    "unapologetically you",
    "life, the truth",
    "great hand",
    "killosophy",
    "healology",
    "wealth of words",
    "shaping the dream",
    "dream big",
    "brain drain",
    "voice of reason",
    "mountain of ignorance",
    "slaying dragons",
    "master of stupidity",
    "light in the heart",
    "art of preparation",
    "art of being",
    "art of body language",
    "art of action",
    "become a better you",
    "simple reminders",
)

NOISY_AUTHORS = {
    "debasish-mridha",
    "lailah-gifty-akita",
    "sunday-adelaja",
    "matshona-dhliwayo",
    "mehmet-murat-ildan",
    "dada-bhagwan",
    "deyth-banger",
    "ernest-agyemang-yeboah",
    "mokokoma-mokhonoana",
    "suzy-kassem",
    "steve-maraboli",
    "amit-kalantri",
    "amit-kalantry",
    "dejan-stojanovic",
    "israelmore-ayivor",
    "sierra-d-waters",
    "abhijit-naskar",
    "anonymous",
    "pablo",
}

NEGATIVE_TAGS = {
    "love",
    "romance",
    "relationships",
    "relationship",
    "friendship",
    "boyfriend",
    "girlfriend",
    "husband",
    "wife",
    "marriage",
    "kiss",
    "sex",
    "dating",
    "soulmates",
    "heartbreak",
    "wedding",
    "cute",
    "beauty",
}

WEAK_SIGNAL_TAGS = {
    "life",
    "inspirational",
    "motivation",
    "motivational",
    "success",
    "happiness",
    "hope",
    "dreams",
    "smile",
    "humor",
    "funny",
    "quotes",
    "life-quotes",
    "inspirational-quotes",
}

ROMANCE_TERMS = {
    "boyfriend",
    "girlfriend",
    "husband",
    "wife",
    "marriage",
    "romance",
    "love",
    "wedding",
    "heartbreak",
}

GOOD_SOURCE_PATTERNS = (
    "essay",
    "essays",
    "letters",
    "autobiography",
    "speech",
    "debates",
    "republic",
    "war",
    "education",
    "mathematician",
    "history",
    "criticism",
    "philosophy",
    "poems",
    "poetry",
    "action",
    "origin",
    "city",
    "journal",
    "stories",
)

COMPLETION_HINTS = {
    "progress",
    "shape",
    "build",
    "create",
    "reason",
    "truth",
    "order",
    "freedom",
    "justice",
    "design",
    "craft",
    "knowledge",
    "work",
    "writing",
    "art",
    "learn",
    "architecture",
    "music",
    "poetry",
    "system",
}

STOPWORDS = {
    "about",
    "after",
    "again",
    "against",
    "being",
    "between",
    "could",
    "does",
    "from",
    "have",
    "into",
    "more",
    "must",
    "only",
    "same",
    "than",
    "that",
    "their",
    "them",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "when",
    "with",
    "would",
    "your",
    "ours",
}

DELIVERABLE_HINTS = {
    "code": {"code", "script", "module", "feature", "system", "implementation", "tool"},
    "docs": {"doc", "docs", "write", "writing", "guide", "spec", "knowledge"},
    "document": {"doc", "docs", "document", "writing", "guide", "spec", "knowledge"},
    "analysis": {"analysis", "research", "investigation", "model", "reason", "truth"},
    "process": {"process", "policy", "workflow", "governance", "organization", "operations"},
}


def normalize_space(value: str) -> str:
    return " ".join((value or "").split()).strip()


def normalize_quote_text(value: str) -> str:
    value = normalize_space(value)
    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2026": "...",
        "\u00a0": " ",
    }
    for source, target in replacements.items():
        value = value.replace(source, target)
    return value.strip(" \"")


def normalize_identifier(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return value or "unknown"


def split_author_source(raw_author: str) -> tuple[str, str]:
    raw_author = normalize_space(raw_author)
    if ", " in raw_author:
        author, source = raw_author.split(", ", 1)
        return author.strip(), source.strip()
    return raw_author, ""


def detect_source_kind(source_title: str) -> str:
    source_title = source_title.lower()
    if "speech" in source_title or "debates" in source_title:
        return "speech"
    if "letters" in source_title:
        return "letters"
    if "autobiography" in source_title or "memoir" in source_title or "journal" in source_title:
        return "memoir"
    if "essay" in source_title or "essays" in source_title:
        return "essay"
    if "poem" in source_title or "poetry" in source_title or "poems" in source_title:
        return "poetry"
    if "war" in source_title or "history" in source_title or "republic" in source_title:
        return "treatise"
    return "book"


def tokenize(value: str) -> set[str]:
    tokens = {
        token
        for token in re.findall(r"[a-z0-9][a-z0-9\-]{2,}", value.lower())
        if token not in STOPWORDS and not token.isdigit()
    }
    return tokens


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def calculate_brevity_score(quote_text: str) -> float:
    length = len(quote_text)
    if length <= 45 or length >= 240:
        return 0.0
    midpoint = 110
    spread = 75
    distance = abs(length - midpoint)
    return round(clamp(1.0 - (distance / spread), 0.0, 1.0), 3)


def calculate_clarity_score(quote_text: str) -> float:
    penalties = 0.0
    if "..." in quote_text:
        penalties += 0.2
    if quote_text.count("?") > 1:
        penalties += 0.15
    if "[" in quote_text or "]" in quote_text:
        penalties += 0.2
    if len(re.findall(r"\b(I|you|we)\b", quote_text)) > 3:
        penalties += 0.1
    if len(quote_text) > 180:
        penalties += 0.15
    score = clamp(1.0 - penalties, 0.0, 1.0)
    return round(score, 3)


def score_domains(tags: list[str], text_blob: str) -> dict[str, int]:
    scores: dict[str, int] = {}
    for domain, hints in DOMAIN_HINTS.items():
        tag_hits = sum(3 for hint in hints if hint in tags)
        text_hits = sum(1 for hint in hints if hint in text_blob)
        scores[domain] = tag_hits + text_hits
    return scores


def classify_domains(tags: list[str], text_blob: str) -> tuple[list[str], dict[str, int]]:
    domain_scores = score_domains(tags, text_blob)
    primary_domain = max(domain_scores, key=domain_scores.get)
    primary_score = domain_scores[primary_domain]
    if primary_score < 3:
        return [], domain_scores
    domains = [primary_domain]
    for domain, score in sorted(domain_scores.items(), key=lambda item: item[1], reverse=True):
        if domain == primary_domain:
            continue
        if score >= primary_score - 2 and score >= 4:
            domains.append(domain)
    return domains, domain_scores


def classify_subdomains(domain: str, text_blob: str) -> list[str]:
    subdomains: list[str] = []
    for subdomain, hints in SUBDOMAIN_HINTS[domain].items():
        if any(hint in text_blob for hint in hints):
            subdomains.append(subdomain)
    return subdomains or [domain]


def classify_tone(domains: list[str], text_blob: str) -> list[str]:
    tone = ["ceremonial"]
    if any(token in text_blob for token in {"build", "create", "design", "craft", "structure"}):
        tone.append("constructive")
    if any(token in text_blob for token in {"truth", "knowledge", "reason", "learn"}):
        tone.append("reflective")
    if any(token in text_blob for token in {"justice", "freedom", "order", "peace"}):
        tone.append("civic")
    if any(domain == "art-thought" for domain in domains):
        tone.append("expressive")
    return sorted(set(tone))


def classify_keywords(tags: list[str], text_blob: str, domains: list[str], subdomains: list[str]) -> list[str]:
    keywords = list(subdomains)
    for domain in domains:
        keywords.extend(sorted(DOMAIN_HINTS[domain]))
    keywords.extend(tag for tag in tags if tag not in NEGATIVE_TAGS and tag not in WEAK_SIGNAL_TAGS)
    filtered = []
    for keyword in keywords:
        token = normalize_identifier(keyword).replace("-", " ")
        if len(token) < 4:
            continue
        if token not in filtered:
            filtered.append(token)
    return filtered[:10]


def classify_task_fit_hints(domains: list[str], subdomains: list[str]) -> list[str]:
    hints: list[str] = []
    for domain in domains:
        hints.extend(DOMAIN_TASK_HINTS[domain])
    for subdomain in subdomains:
        hints.append(normalize_identifier(subdomain))
    deduped: list[str] = []
    for hint in hints:
        if hint not in deduped:
            deduped.append(hint)
    return deduped[:8]


def is_noise_source(source_title: str) -> bool:
    source_title_lower = source_title.lower()
    return any(pattern in source_title_lower for pattern in GENERIC_SOURCE_PATTERNS)


def row_contains_romance(tags: list[str], text_blob: str) -> bool:
    if NEGATIVE_TAGS.intersection(tags):
        return True
    return any(term in text_blob for term in ROMANCE_TERMS)


def infer_min_task_size(domains: list[str], library_score: float) -> str:
    if library_score >= 0.85 and "governance" in domains:
        return "large"
    if library_score >= 0.75:
        return "medium"
    return "medium"


def build_candidate(
    row: dict[str, str],
    author_counts: Counter[str],
    source_counts: Counter[str],
) -> dict[str, Any] | None:
    quote_original = normalize_quote_text(row.get("quote", ""))
    if len(quote_original) < 45 or len(quote_original) > 240:
        return None

    author_display, source_title = split_author_source(row.get("author", ""))
    if not author_display or not source_title:
        return None

    author_normalized = normalize_identifier(author_display)
    if author_normalized in NOISY_AUTHORS:
        return None
    if is_noise_source(source_title):
        return None

    tags = [tag.strip().lower() for tag in row.get("category", "").split(",") if tag.strip()]
    text_blob = " ".join([quote_original.lower(), source_title.lower(), " ".join(tags)])
    if row_contains_romance(tags, text_blob):
        return None
    if quote_original.count("?") > 1 or "[" in quote_original or "]" in quote_original:
        return None

    domains, domain_scores = classify_domains(tags, text_blob)
    if not domains:
        return None

    weak_signal_count = sum(1 for tag in tags if tag in WEAK_SIGNAL_TAGS)
    completion_hits = sum(1 for hint in COMPLETION_HINTS if hint in text_blob)
    source_bonus = 2 if any(pattern in source_title.lower() for pattern in GOOD_SOURCE_PATTERNS) else 0
    author_frequency = author_counts[author_display.lower()]
    source_frequency = source_counts[source_title.lower()]
    frequency_penalty = max(0.0, math.log2(max(author_frequency, 1) / 40.0))
    frequency_penalty += max(0.0, math.log2(max(source_frequency, 1) / 25.0))

    curation_score = (
        domain_scores[domains[0]] * 2.0
        + completion_hits
        + source_bonus
        - weak_signal_count * 0.7
        - frequency_penalty
    )
    if curation_score < 7:
        return None

    subdomains = classify_subdomains(domains[0], text_blob)
    keywords = classify_keywords(tags, text_blob, domains, subdomains)
    task_fit_hints = classify_task_fit_hints(domains, subdomains)
    brevity_score = calculate_brevity_score(quote_original)
    clarity_score = calculate_clarity_score(quote_original)
    if brevity_score <= 0.0 or clarity_score < 0.55:
        return None

    completion_modes = []
    for domain in domains:
        mode = DOMAIN_DEFAULT_MODES[domain]
        if mode not in completion_modes:
            completion_modes.append(mode)

    source_kind = detect_source_kind(source_title)
    source_tier = "secondary" if source_title else "unverified"
    library_score = clamp((curation_score - 7.0) / 18.0, 0.0, 1.0)

    candidate = {
        "id": "",
        "quote_original": quote_original,
        "quote_display": {"en": quote_original},
        "author": {
            "display": author_display,
            "normalized": author_normalized,
        },
        "source": {
            "title": source_title,
            "container": "",
            "year": None,
            "detail": "",
            "kind": source_kind,
        },
        "provenance": {
            "source_tier": source_tier,
            "source_note": "Parsed from the author/source field in quotes.csv.",
            "collected_from": "quotes.csv",
            "review_status": "pending",
        },
        "classification": {
            "era_domains": domains,
            "completion_modes": completion_modes,
            "subdomains": subdomains,
            "tone": classify_tone(domains, text_blob),
            "keywords": keywords,
        },
        "retrieval": {
            "task_fit_hints": task_fit_hints,
            "brevity_score": brevity_score,
            "clarity_score": clarity_score,
            "library_score": round(library_score, 3),
        },
        "constraints": {
            "min_task_size": infer_min_task_size(domains, library_score),
            "avoid_for": ["bugfix-trivial", "chat-smalltalk"],
        },
        "curation": {
            "score": round(curation_score, 3),
            "author_frequency": author_frequency,
            "source_frequency": source_frequency,
            "weak_signal_count": weak_signal_count,
            "domain_scores": domain_scores,
            "source_row": {
                "category": row.get("category", ""),
            },
        },
    }
    return candidate


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
    return records


def write_jsonl(path: str | Path, records: list[dict[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True))
            handle.write("\n")


def build_counts(rows: list[dict[str, str]]) -> tuple[Counter[str], Counter[str]]:
    author_counts: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()
    for row in rows:
        author_display, source_title = split_author_source(row.get("author", ""))
        if author_display:
            author_counts[author_display.lower()] += 1
        if source_title:
            source_counts[source_title.lower()] += 1
    return author_counts, source_counts


def load_request_tokens(request: dict[str, Any]) -> set[str]:
    tokens = set()
    tokens.update(tokenize(request.get("task_summary", "")))
    for keyword in request.get("keywords", []):
        tokens.update(tokenize(keyword))
    deliverable_type = str(request.get("deliverable_type", "")).strip().lower()
    if deliverable_type == "doc":
        deliverable_type = "docs"
    tokens.update(DELIVERABLE_HINTS.get(deliverable_type, set()))
    return tokens
