from __future__ import annotations

import argparse
import json
import re
from typing import Any

from quote_library import ALLOWED_DOMAINS, ALLOWED_MODES, read_jsonl, tokenize
from select_quote import load_request, select_quotes

DIVIDER_LINE = "----------"
COMPLETION_HINTS = {
    "finish",
    "finished",
    "complete",
    "completed",
    "ship",
    "shipped",
    "deliver",
    "delivered",
    "release",
    "publish",
    "merged",
    "done",
    "完成",
    "交付",
    "发布",
    "收尾",
    "上线",
}
SMALLTALK_HINTS = {"hello", "hi", "hey", "greeting", "thanks", "thank", "你好", "谢谢", "打招呼"}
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
HIGH_RISK_PHRASES = {"white man"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Select and render a Civilization-style completion quote payload."
    )
    parser.add_argument(
        "--library",
        default="assets/quotes/approved_quotes.jsonl",
        help="Path to the approved quote library JSONL.",
    )
    parser.add_argument("--input", help="Path to a JSON request file.", default="")
    parser.add_argument("--input-json", help="Inline JSON request payload.", default="")
    return parser.parse_args()


def _preferred_quote_text(candidate: dict[str, Any]) -> float:
    quote = candidate["quote_original"].strip()
    length = len(quote)
    target = 110
    spread = 80
    length_score = max(0.0, 1.0 - (abs(length - target) / spread))
    punctuation_penalty = 0.12 * quote.count("?")
    if "..." in quote:
        punctuation_penalty += 0.1
    if quote.endswith((".", "!", "”", '"')):
        length_score += 0.08
    return round(length_score - punctuation_penalty, 4)


def _resolve_user_language(request: dict[str, Any]) -> str:
    language = (request.get("user_language") or "en").strip()
    return language or "en"


def _language_prefix(language: str) -> str:
    return language.split("-", 1)[0].lower()


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def _detect_text_language(text: str) -> str:
    return "zh-CN" if _has_cjk(text) else "en"


def _select_quote_text(record: dict[str, Any], user_language: str) -> str:
    display = record.get("quote_display", {})
    if user_language in display and display[user_language]:
        return display[user_language]

    prefix = _language_prefix(user_language)
    if prefix in display and display[prefix]:
        return display[prefix]

    if prefix == "zh":
        for key in ("zh-CN", "zh"):
            if display.get(key):
                return display[key]
    if prefix == "en":
        for key in ("en", "en-US", "en-GB"):
            if display.get(key):
                return display[key]

    if display.get("en"):
        return display["en"]
    if display.get("zh-CN"):
        return display["zh-CN"]
    if display.get("zh"):
        return display["zh"]
    return record["quote_original"]


def _same_language_family(user_language: str, text_language: str) -> bool:
    return _language_prefix(user_language) == _language_prefix(text_language)


def _looks_like_completed_task(request: dict[str, Any]) -> bool:
    summary = str(request.get("task_summary", "")).strip()
    summary_tokens = tokenize(summary)
    keyword_tokens = set()
    for keyword in request.get("keywords", []):
        keyword_tokens.update(tokenize(str(keyword)))

    if summary_tokens & SMALLTALK_HINTS:
        return False
    if keyword_tokens & SMALLTALK_HINTS:
        return False

    evidence = 0
    if len(summary_tokens) >= 4:
        evidence += 1
    if len(request.get("keywords", [])) >= 2:
        evidence += 1
    deliverable_type = str(request.get("deliverable_type", "")).strip().lower()
    if deliverable_type in {"code", "doc", "docs", "document", "analysis", "process", "report"}:
        evidence += 1
    if (summary_tokens | keyword_tokens) & COMPLETION_HINTS:
        evidence += 1

    return evidence >= 2


def _is_design_document_task(request: dict[str, Any]) -> bool:
    strict_tokens = set(tokenize(str(request.get("task_summary", ""))))
    for keyword in request.get("keywords", []):
        strict_tokens.update(tokenize(str(keyword)))
    return bool(strict_tokens & DESIGN_TASK_TERMS) or str(request.get("deliverable_type", "")).lower() in {"document", "docs"}


def _is_high_risk_record(record: dict[str, Any]) -> bool:
    blob = " ".join(
        [
            record.get("quote_original", ""),
            record.get("source", {}).get("title", ""),
            record.get("author", {}).get("display", ""),
            " ".join(record.get("classification", {}).get("keywords", [])),
        ]
    ).lower()
    return bool(tokenize(blob) & HIGH_RISK_TERMS) or any(phrase in blob for phrase in HIGH_RISK_PHRASES)


def _fallback_select(library: list[dict[str, Any]], request: dict[str, Any]) -> dict[str, Any]:
    completion_class = request.get("completion_class", "")
    completion_mode = request.get("completion_mode", "")
    if completion_class not in ALLOWED_DOMAINS or completion_mode not in ALLOWED_MODES:
        return {"status": "no_match"}
    if not _looks_like_completed_task(request):
        return {"status": "no_match"}
    if _is_design_document_task(request):
        # Design-document tasks should not use fallback because topic drift is
        # costly; rely on ranked selection or return no_match.
        return {"status": "no_match"}

    recent_ids = set(request.get("recent_quote_ids", []))
    strict_tokens = set(tokenize(str(request.get("task_summary", ""))))
    for keyword in request.get("keywords", []):
        strict_tokens.update(tokenize(str(keyword)))
    candidates = [
        record
        for record in library
        if completion_class in record.get("classification", {}).get("era_domains", [])
        and completion_mode in record.get("classification", {}).get("completion_modes", [])
    ]
    if not candidates:
        return {"status": "no_match"}

    filtered: list[dict[str, Any]] = []
    for record in candidates:
        if _is_high_risk_record(record):
            continue
        candidate_tokens = set(tokenize(record.get("quote_original", "")))
        candidate_tokens.update(tokenize(" ".join(record.get("classification", {}).get("keywords", []))))
        candidate_tokens.update(tokenize(" ".join(record.get("retrieval", {}).get("task_fit_hints", [])).replace("-", " ")))
        if len(strict_tokens & candidate_tokens) == 0:
            continue
        filtered.append(record)
    if not filtered:
        return {"status": "no_match"}

    def fallback_rank(record: dict[str, Any]) -> tuple[int, float]:
        selected_text = _select_quote_text(record, _resolve_user_language(request))
        language_match = 1 if _same_language_family(_resolve_user_language(request), _detect_text_language(selected_text)) else 0
        base = (
            record.get("retrieval", {}).get("library_score", 0.0)
            + record.get("retrieval", {}).get("clarity_score", 0.0)
            + record.get("retrieval", {}).get("brevity_score", 0.0)
        )
        if record.get("id") in recent_ids:
            base -= 1.0
        return language_match, base

    best = sorted(filtered, key=fallback_rank, reverse=True)[0]
    return {"status": "ok", "candidates": [{"id": best["id"]}], "selection_mode": "fallback"}


def pick_final_candidate(candidates: list[dict[str, Any]], request: dict[str, Any]) -> dict[str, Any]:
    language = _resolve_user_language(request)

    def rank_key(candidate: dict[str, Any]) -> tuple[int, float]:
        selected_text = _select_quote_text(candidate, language)
        has_same_language = 1 if _same_language_family(language, _detect_text_language(selected_text)) else 0
        return has_same_language, _preferred_quote_text(candidate)

    return sorted(candidates, key=rank_key, reverse=True)[0]


def render_finish_quote(library: list[dict[str, Any]], request: dict[str, Any]) -> dict[str, Any]:
    selection = select_quotes(library, request)
    selection_mode = "ranked"
    if selection.get("status") != "ok":
        selection = _fallback_select(library, request)
        selection_mode = selection.get("selection_mode", "no_match")
        if selection.get("status") != "ok":
            return {"status": "no_match"}

    by_id = {record["id"]: record for record in library}
    candidate_reasons = {
        item.get("id"): item.get("match_reason", {})
        for item in selection.get("candidates", [])
    }
    shortlist: list[dict[str, Any]] = []
    for item in selection["candidates"]:
        record = by_id.get(item["id"])
        if record is not None:
            shortlist.append(record)
    if not shortlist:
        return {"status": "no_match"}

    user_language = _resolve_user_language(request)
    final_record = pick_final_candidate(shortlist, request)
    quote_text = _select_quote_text(final_record, user_language)
    quote_text_language = _detect_text_language(quote_text)
    needs_translation = not _same_language_family(user_language, quote_text_language)

    return {
        "status": "ok",
        "id": final_record["id"],
        "quote_original": final_record["quote_original"],
        "quote_text": quote_text,
        "quote_text_language": quote_text_language,
        "needs_translation": needs_translation,
        "user_language": user_language,
        "author": final_record["author"]["display"],
        "source_title": final_record["source"]["title"],
        "divider": DIVIDER_LINE,
        "selection_mode": selection_mode,
        "selection_profile": selection.get("profile", {}),
        "match_reason": candidate_reasons.get(final_record["id"], {}),
        "rejected_candidates": selection.get("rejected_candidates", []),
    }


def main() -> None:
    args = parse_args()
    request = load_request(args)
    library = read_jsonl(args.library)
    response = render_finish_quote(library, request)
    print(json.dumps(response, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
