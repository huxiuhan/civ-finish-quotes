from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

from quote_library import ALLOWED_DOMAINS, ALLOWED_MODES, read_jsonl, tokenize
from select_quote import load_request, select_quotes

DIVIDER_LINE = "----------"
HISTORY_WINDOW = timedelta(hours=24)
HISTORY_ENV_VAR = "CIV_FINISH_QUOTES_HISTORY_PATH"
HISTORY_DIRNAME = "civ-finish-quotes"
HISTORY_FILENAME = "quote-history.jsonl"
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
    parser.add_argument(
        "--history-path",
        help="Override path for the local quote history JSONL.",
        default="",
    )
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

    fresh_filtered = [record for record in filtered if record.get("id") not in recent_ids]
    candidate_pool = fresh_filtered if fresh_filtered else filtered

    def fallback_rank(record: dict[str, Any]) -> tuple[int, float]:
        selected_text = _select_quote_text(record, _resolve_user_language(request))
        language_match = 1 if _same_language_family(_resolve_user_language(request), _detect_text_language(selected_text)) else 0
        base = (
            record.get("retrieval", {}).get("library_score", 0.0)
            + record.get("retrieval", {}).get("clarity_score", 0.0)
            + record.get("retrieval", {}).get("brevity_score", 0.0)
        )
        return language_match, base

    best = sorted(candidate_pool, key=fallback_rank, reverse=True)[0]
    return {
        "status": "ok",
        "candidates": [{"id": best["id"]}],
        "selection_mode": "fallback",
        "profile": {
            "recent_avoidance_applied": bool(recent_ids),
            "recent_fallback_used": bool(recent_ids) and not fresh_filtered,
        },
    }


def _resolve_history_path(history_path: str | Path | None = None) -> Path:
    if history_path:
        return Path(history_path).expanduser()

    env_path = os.environ.get(HISTORY_ENV_VAR, "").strip()
    if env_path:
        return Path(env_path).expanduser()

    home = Path.home()
    if sys.platform == "darwin":
        cache_root = home / "Library" / "Caches"
    elif os.name == "nt":
        cache_root = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    else:
        cache_root = Path(os.environ.get("XDG_CACHE_HOME", home / ".cache"))
    return cache_root / HISTORY_DIRNAME / HISTORY_FILENAME


def _fallback_history_path() -> Path:
    return Path(__file__).resolve().parents[1] / ".cache" / HISTORY_DIRNAME / HISTORY_FILENAME


def _candidate_history_paths(history_path: str | Path | None = None) -> list[Path]:
    primary = _resolve_history_path(history_path)
    if history_path or os.environ.get(HISTORY_ENV_VAR, "").strip():
        return [primary]
    return [primary, _fallback_history_path()]


def _normalize_now(now: datetime | None = None) -> datetime:
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _parse_history_timestamp(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _format_history_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _load_recent_history(
    history_path: str | Path | None = None,
    now: datetime | None = None,
) -> list[dict[str, str]]:
    cutoff = _normalize_now(now) - HISTORY_WINDOW
    for path in _candidate_history_paths(history_path):
        if not path.exists():
            continue

        recent_records: list[dict[str, str]] = []
        try:
            with path.open(encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(record, dict):
                        continue
                    quote_id = record.get("id")
                    selected_at = record.get("selected_at")
                    if not isinstance(quote_id, str) or not quote_id:
                        continue
                    if not isinstance(selected_at, str):
                        continue
                    parsed = _parse_history_timestamp(selected_at)
                    if parsed is None or parsed < cutoff:
                        continue
                    recent_records.append(
                        {
                            "id": quote_id,
                            "selected_at": _format_history_timestamp(parsed),
                        }
                    )
        except OSError:
            continue
        return recent_records
    return []


def _write_history(
    records: list[dict[str, str]],
    history_path: str | Path | None = None,
) -> None:
    for path in _candidate_history_paths(history_path):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", encoding="utf-8") as handle:
                for record in records:
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            return
        except OSError:
            continue


def _merge_recent_quote_ids(request: dict[str, Any], recent_history: list[dict[str, str]]) -> dict[str, Any]:
    merged_request = dict(request)
    seen: set[str] = set()
    merged_ids: list[str] = []

    for quote_id in request.get("recent_quote_ids", []):
        if isinstance(quote_id, str) and quote_id and quote_id not in seen:
            seen.add(quote_id)
            merged_ids.append(quote_id)

    for record in recent_history:
        quote_id = record["id"]
        if quote_id not in seen:
            seen.add(quote_id)
            merged_ids.append(quote_id)

    merged_request["recent_quote_ids"] = merged_ids
    return merged_request


def pick_final_candidate(candidates: list[dict[str, Any]], request: dict[str, Any]) -> dict[str, Any]:
    language = _resolve_user_language(request)

    def rank_key(candidate: dict[str, Any]) -> tuple[int, float]:
        selected_text = _select_quote_text(candidate, language)
        has_same_language = 1 if _same_language_family(language, _detect_text_language(selected_text)) else 0
        return has_same_language, _preferred_quote_text(candidate)

    return sorted(candidates, key=rank_key, reverse=True)[0]


def render_finish_quote(
    library: list[dict[str, Any]],
    request: dict[str, Any],
    history_path: str | Path | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    current_time = _normalize_now(now)
    recent_history = _load_recent_history(history_path=history_path, now=current_time)
    request = _merge_recent_quote_ids(request, recent_history)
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
    recent_history.append(
        {
            "id": final_record["id"],
            "selected_at": _format_history_timestamp(current_time),
        }
    )
    _write_history(recent_history, history_path=history_path)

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
    response = render_finish_quote(library, request, history_path=args.history_path)
    print(json.dumps(response, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
