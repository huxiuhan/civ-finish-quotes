from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from quote_library import ALLOWED_DOMAINS, ALLOWED_MODES, load_request_tokens, read_jsonl, tokenize

DESIGN_TASK_TERMS = {
    "architecture",
    "design",
    "document",
    "docs",
    "model",
    "object",
    "schema",
    "stack",
    "svg",
    "layer",
    "studio",
    "system",
}

SENSITIVE_TASK_TERMS = {
    "race",
    "racial",
    "ethnic",
    "colonial",
    "colonization",
    "war",
    "religion",
    "religious",
    "genocide",
    "oppression",
    "压迫",
    "种族",
    "殖民",
    "战争",
    "宗教",
}

HIGH_RISK_PHRASES = {
    "white man",
    "my people",
    "the dead are not powerless",
}

HIGH_RISK_TERMS = {
    "white",
    "race",
    "racial",
    "ethnic",
    "tribe",
    "colonial",
    "colonization",
    "slavery",
    "genocide",
    "massacre",
    "martyr",
    "persecution",
    "oppression",
    "war",
    "battlefield",
    "execution",
    "blood",
}

NO_MATCH_THRESHOLD = 2.0
DESIGN_RELEVANCE_FLOOR = 3.2


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Select top quote candidates for a completed task.")
    parser.add_argument(
        "--library",
        default="assets/quotes/approved_quotes.jsonl",
        help="Path to the approved quote library JSONL.",
    )
    parser.add_argument("--input", help="Path to a JSON request file.", default="")
    parser.add_argument("--input-json", help="Inline JSON request payload.", default="")
    return parser.parse_args()


def load_request(args: argparse.Namespace) -> dict[str, Any]:
    if args.input_json:
        return json.loads(args.input_json)
    if args.input:
        return json.loads(Path(args.input).read_text(encoding="utf-8"))
    return json.load(sys.stdin)


def _request_strict_tokens(request: dict[str, Any]) -> set[str]:
    tokens = set(tokenize(request.get("task_summary", "")))
    for keyword in request.get("keywords", []):
        tokens.update(tokenize(str(keyword)))
    return tokens


def _task_profile(request: dict[str, Any], strict_tokens: set[str]) -> dict[str, Any]:
    completion_class = request.get("completion_class", "")
    completion_mode = request.get("completion_mode", "")
    deliverable = str(request.get("deliverable_type", "")).lower()

    is_design_task = bool(strict_tokens & DESIGN_TASK_TERMS) or deliverable in {"document", "docs"}
    is_sensitive_topic = bool(strict_tokens & SENSITIVE_TASK_TERMS)
    remapped = False

    # Governance+organization is too broad for architecture/design docs.
    # Re-map to engineering/build to avoid policy/historical quote drift.
    if (
        completion_class == "governance"
        and completion_mode == "organization"
        and is_design_task
    ):
        completion_class = "engineering"
        completion_mode = "build"
        remapped = True

    return {
        "completion_class": completion_class,
        "completion_mode": completion_mode,
        "is_design_task": is_design_task,
        "is_sensitive_topic": is_sensitive_topic,
        "remapped": remapped,
    }


def _candidate_blob(candidate: dict[str, Any]) -> str:
    parts = [
        candidate.get("quote_original", ""),
        candidate.get("source", {}).get("title", ""),
        candidate.get("author", {}).get("display", ""),
        " ".join(candidate.get("classification", {}).get("keywords", [])),
        " ".join(candidate.get("classification", {}).get("subdomains", [])),
    ]
    return " ".join(parts).lower()


def _is_high_risk_candidate(candidate: dict[str, Any]) -> bool:
    blob = _candidate_blob(candidate)
    if any(phrase in blob for phrase in HIGH_RISK_PHRASES):
        return True
    blob_tokens = tokenize(blob)
    return bool(blob_tokens & HIGH_RISK_TERMS)


def score_candidate(
    candidate: dict[str, Any],
    request: dict[str, Any],
    request_tokens: set[str],
    strict_tokens: set[str],
    profile: dict[str, Any],
) -> tuple[float, dict[str, float], str]:
    quote_tokens = tokenize(candidate["quote_original"])
    keyword_tokens = set()
    for keyword in candidate["classification"]["keywords"]:
        keyword_tokens.update(tokenize(keyword))

    hint_tokens = set()
    for hint in candidate["retrieval"]["task_fit_hints"]:
        hint_tokens.update(tokenize(hint.replace("-", " ")))
    for subdomain in candidate["classification"]["subdomains"]:
        hint_tokens.update(tokenize(subdomain))

    strict_overlap = len(strict_tokens & (quote_tokens | keyword_tokens | hint_tokens))
    min_strict_overlap = 2 if profile["is_design_task"] else 1
    if strict_overlap < min_strict_overlap:
        return 0.0, {"strict_overlap": float(strict_overlap)}, "low_relevance"

    high_risk = _is_high_risk_candidate(candidate)
    if high_risk and not profile["is_sensitive_topic"]:
        return 0.0, {"strict_overlap": float(strict_overlap)}, "high_risk_theme"

    overlap_keywords = len(request_tokens & keyword_tokens)
    overlap_hints = len(request_tokens & hint_tokens)
    overlap_quote = len(request_tokens & quote_tokens)

    risk_penalty = 0.0
    if high_risk and profile["is_sensitive_topic"]:
        risk_penalty = -1.4

    score = overlap_keywords * 2.0
    score += overlap_hints * 1.4
    score += overlap_quote * 0.8
    score += candidate["retrieval"]["brevity_score"] * 0.5
    score += candidate["retrieval"]["clarity_score"] * 0.6
    score += candidate["retrieval"].get("library_score", 0.0) * 0.4
    score += risk_penalty
    if profile["is_design_task"]:
        score += overlap_hints * 0.4

    recent_ids = set(request.get("recent_quote_ids", []))
    if candidate["id"] in recent_ids:
        score -= 1.5

    relevance_floor = DESIGN_RELEVANCE_FLOOR if profile["is_design_task"] else NO_MATCH_THRESHOLD
    if score < relevance_floor:
        return round(score, 3), {
            "strict_overlap": float(strict_overlap),
            "overlap_keywords": float(overlap_keywords),
            "overlap_hints": float(overlap_hints),
            "overlap_quote": float(overlap_quote),
            "relevance_floor": float(relevance_floor),
        }, "low_relevance"

    details = {
        "completion_class_score": 1.0,
        "completion_mode_score": 1.0,
        "keyword_score": float(overlap_keywords * 2.0),
        "task_summary_score": float(overlap_hints * 1.4 + overlap_quote * 0.8),
        "risk_penalty": float(risk_penalty),
        "strict_overlap": float(strict_overlap),
        "relevance_floor": float(relevance_floor),
        "final_score": float(round(score, 3)),
    }
    return round(score, 3), details, ""


def select_quotes(library: list[dict[str, Any]], request: dict[str, Any]) -> dict[str, Any]:
    strict_tokens = _request_strict_tokens(request)
    if not strict_tokens:
        return {"status": "no_match", "reason": "empty_request_tokens"}

    profile = _task_profile(request, strict_tokens)
    completion_class = profile["completion_class"]
    completion_mode = profile["completion_mode"]
    if completion_class not in ALLOWED_DOMAINS or completion_mode not in ALLOWED_MODES:
        return {"status": "no_match", "reason": "invalid_completion_class_or_mode"}

    request_tokens = load_request_tokens(request)
    request_tokens.update(tokenize(completion_class))
    request_tokens.update(tokenize(completion_mode))

    ranked: list[tuple[float, dict[str, Any], dict[str, float]]] = []
    rejected_candidates: list[dict[str, str]] = []
    for candidate in library:
        if completion_class not in candidate["classification"]["era_domains"]:
            continue
        if completion_mode not in candidate["classification"]["completion_modes"]:
            continue
        score, details, reject_reason = score_candidate(
            candidate,
            request,
            request_tokens,
            strict_tokens,
            profile,
        )
        if reject_reason:
            if len(rejected_candidates) < 20:
                rejected_candidates.append({"id": candidate["id"], "reason": reject_reason})
            continue
        ranked.append((score, candidate, details))

    ranked.sort(key=lambda item: item[0], reverse=True)
    if not ranked:
        return {
            "status": "no_match",
            "reason": "no_candidate_after_filters",
            "rejected_candidates": rejected_candidates,
            "profile": profile,
        }

    recent_ids = {
        quote_id
        for quote_id in request.get("recent_quote_ids", [])
        if isinstance(quote_id, str) and quote_id
    }
    fresh_ranked = [item for item in ranked if item[1]["id"] not in recent_ids]
    selected_ranked = fresh_ranked if fresh_ranked else ranked

    candidates = []
    for score, candidate, details in selected_ranked[:5]:
        candidates.append(
            {
                "id": candidate["id"],
                "quote_original": candidate["quote_original"],
                "author": candidate["author"]["display"],
                "source_title": candidate["source"]["title"],
                "score": score,
                "match_reason": details,
            }
        )
    return {
        "status": "ok",
        "candidates": candidates,
        "rejected_candidates": rejected_candidates,
        "profile": {
            **profile,
            "recent_avoidance_applied": bool(recent_ids),
            "recent_fallback_used": bool(recent_ids) and not fresh_ranked,
        },
    }


def main() -> None:
    args = parse_args()
    request = load_request(args)
    library = read_jsonl(args.library)
    response = select_quotes(library, request)
    print(json.dumps(response, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
