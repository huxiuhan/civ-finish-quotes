# Quote Schemas

This skill uses two JSONL datasets:

- `assets/quotes/raw_candidates.jsonl`
- `assets/quotes/approved_quotes.jsonl`

The raw candidate file is the normalized review pool created from `quotes.csv`.
The approved file is the runtime library used by `scripts/select_quote.py`.
Runtime usage and rebuilds no longer require `quotes.csv`; they use the checked-in JSONL files.

## Runtime Approved Schema

Each line is one JSON object with these fields:

```json
{
  "id": "q_engineering_build_001",
  "quote_original": "We shape our buildings; thereafter they shape us.",
  "quote_display": {
    "en": "We shape our buildings; thereafter they shape us."
  },
  "author": {
    "display": "Winston Churchill",
    "normalized": "winston-churchill"
  },
  "source": {
    "title": "Speech to the House of Commons",
    "container": "",
    "year": null,
    "detail": "",
    "kind": "speech"
  },
  "provenance": {
    "source_tier": "secondary",
    "source_note": "Parsed from the author/source field in quotes.csv.",
    "collected_from": "quotes.csv",
    "review_status": "approved"
  },
  "classification": {
    "era_domains": ["engineering"],
    "completion_modes": ["build"],
    "subdomains": ["architecture"],
    "tone": ["ceremonial", "constructive"],
    "keywords": ["architecture", "building", "design"]
  },
  "retrieval": {
    "task_fit_hints": ["build-system", "refactor-foundation", "architecture"],
    "brevity_score": 0.89,
    "clarity_score": 0.94,
    "library_score": 0.81
  },
  "constraints": {
    "min_task_size": "medium",
    "avoid_for": ["bugfix-trivial", "chat-smalltalk"]
  },
  "curation": {
    "score": 12.8,
    "author_frequency": 4,
    "source_frequency": 2,
    "weak_signal_count": 0,
    "domain_scores": {
      "science": 1,
      "engineering": 6,
      "governance": 0,
      "art-thought": 0
    },
    "source_row": {
      "category": "architecture, design"
    }
  }
}
```

## Selector Request Schema

`scripts/select_quote.py` expects:

```json
{
  "task_summary": "Implemented the new quote selection pipeline and documented the curation flow.",
  "deliverable_type": "code",
  "completion_class": "engineering",
  "completion_mode": "build",
  "keywords": ["pipeline", "selection", "curation", "script"],
  "user_language": "zh-CN",
  "recent_quote_ids": ["q_engineering_build_001"]
}
```

## Selector Response Schema

Success:

```json
{
  "status": "ok",
  "candidates": [
    {
      "id": "q_engineering_build_008",
      "quote_original": "We shape our buildings; thereafter they shape us.",
      "author": "Winston Churchill",
      "source_title": "Speech to the House of Commons",
      "score": 4.62
    }
  ]
}
```

No fit:

```json
{
  "status": "no_match"
}
```
