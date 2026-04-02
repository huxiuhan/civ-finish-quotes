from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import sys
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import render_finish_quote as render_finish_quote_module  # noqa: E402
from render_finish_quote import render_finish_quote  # noqa: E402


class RenderFinishQuoteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.history_path = Path(self.temp_dir.name) / "quote-history.jsonl"
        self.now = datetime(2026, 4, 2, 12, 0, tzinfo=timezone.utc)
        self.library = [
            {
                "id": "q_engineering_build_001",
                "quote_original": "We shape our buildings; thereafter they shape us.",
                "quote_display": {"en": "We shape our buildings; thereafter they shape us."},
                "author": {"display": "Winston Churchill"},
                "source": {"title": "Speech to the House of Commons"},
                "classification": {
                    "era_domains": ["engineering"],
                    "completion_modes": ["build"],
                    "subdomains": ["architecture"],
                    "keywords": ["architecture", "building", "design"],
                },
                "retrieval": {
                    "task_fit_hints": ["build-system", "refactor-foundation", "architecture"],
                    "brevity_score": 0.88,
                    "clarity_score": 0.95,
                    "library_score": 0.91,
                },
            },
            {
                "id": "q_engineering_build_002",
                "quote_original": "Build first, then refine with patience.",
                "quote_display": {"zh-CN": "先建成，再耐心打磨。"},
                "author": {"display": "Sample Author"},
                "source": {"title": "Sample Source"},
                "classification": {
                    "era_domains": ["engineering"],
                    "completion_modes": ["build"],
                    "subdomains": ["systems"],
                    "keywords": ["build", "system", "refine"],
                },
                "retrieval": {
                    "task_fit_hints": ["build-system", "design-structure"],
                    "brevity_score": 0.9,
                    "clarity_score": 0.95,
                    "library_score": 0.92,
                },
            },
        ]

    def test_render_finish_quote_returns_render_payload(self) -> None:
        request = {
            "task_summary": "Implemented a new build pipeline and finalized architecture updates.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["build", "pipeline", "architecture"],
            "user_language": "en",
            "recent_quote_ids": [],
        }
        result = render_finish_quote(
            self.library,
            request,
            history_path=self.history_path,
            now=self.now,
        )
        self.assertEqual(result["status"], "ok")
        self.assertFalse(result["needs_translation"])
        self.assertEqual(result["divider"], "----------")
        self.assertEqual(result["quote_text_language"], "en")
        self.assertEqual(result["selection_mode"], "ranked")
        self.assertIsInstance(result["selection_profile"], dict)
        self.assertIsInstance(result["match_reason"], dict)
        self.assertIsInstance(result["rejected_candidates"], list)

    def test_render_finish_quote_marks_translation_needed_for_en_user(self) -> None:
        library = [
            {
                "id": "q_engineering_build_900",
                "quote_original": "以秩序铸成系统，以耐心完成工程。",
                "quote_display": {"zh-CN": "以秩序铸成系统，以耐心完成工程。"},
                "author": {"display": "示例作者"},
                "source": {"title": "示例来源"},
                "classification": {
                    "era_domains": ["engineering"],
                    "completion_modes": ["build"],
                    "subdomains": ["systems"],
                    "keywords": ["order", "system", "engineering"],
                },
                "retrieval": {
                    "task_fit_hints": ["build-system", "stabilize-architecture"],
                    "brevity_score": 0.9,
                    "clarity_score": 0.95,
                    "library_score": 0.96,
                },
            }
        ]
        request = {
            "task_summary": "order and system engineering build completed",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["order", "system", "engineering"],
            "user_language": "en",
            "recent_quote_ids": [],
        }
        result = render_finish_quote(
            library,
            request,
            history_path=self.history_path,
            now=self.now,
        )
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["needs_translation"])
        self.assertEqual(result["quote_text_language"], "zh-CN")
        self.assertEqual(result["quote_text"], "以秩序铸成系统，以耐心完成工程。")
        self.assertEqual(result["divider"], "----------")

    def test_render_finish_quote_uses_zh_display_when_available(self) -> None:
        request = {
            "task_summary": "完成系统搭建并交付实现。",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["build", "system", "refine"],
            "user_language": "zh-CN",
            "recent_quote_ids": [],
        }
        result = render_finish_quote(
            self.library,
            request,
            history_path=self.history_path,
            now=self.now,
        )
        self.assertEqual(result["status"], "ok")
        self.assertFalse(result["needs_translation"])
        self.assertEqual(result["divider"], "----------")
        self.assertEqual(result["quote_text"], "先建成，再耐心打磨。")

    def test_render_finish_quote_returns_no_match(self) -> None:
        request = {
            "task_summary": "Said hello and waved.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["hello"],
            "user_language": "en",
            "recent_quote_ids": [],
        }
        result = render_finish_quote(
            self.library,
            request,
            history_path=self.history_path,
            now=self.now,
        )
        self.assertEqual(result, {"status": "no_match"})

    def test_render_finish_quote_accepts_completed_sparse_keywords(self) -> None:
        request = {
            "task_summary": "Finished release handoff and completed final delivery.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["release", "refactor"],
            "user_language": "en",
            "recent_quote_ids": [],
        }
        result = render_finish_quote(
            self.library,
            request,
            history_path=self.history_path,
            now=self.now,
        )
        self.assertEqual(result["status"], "ok")
        self.assertIn(result["selection_mode"], {"ranked", "fallback"})

    def test_render_finish_quote_design_document_does_not_use_unsafe_fallback(self) -> None:
        library = [
            {
                "id": "q_governance_organization_031",
                "quote_original": "The white man will never be alone. Let him be just, and deal kindly with my people. For the dead are not powerless.",
                "quote_display": {
                    "en": "The white man will never be alone. Let him be just, and deal kindly with my people. For the dead are not powerless."
                },
                "author": {"display": "Chief Seattle"},
                "source": {"title": "The Chief Seattle's Speech"},
                "classification": {
                    "era_domains": ["governance"],
                    "completion_modes": ["organization"],
                    "subdomains": ["justice", "leadership"],
                    "keywords": ["justice", "leadership", "peace"],
                },
                "retrieval": {
                    "task_fit_hints": ["define-process", "set-policy", "organize-project"],
                    "brevity_score": 0.93,
                    "clarity_score": 1.0,
                    "library_score": 0.78,
                },
            }
        ]
        request = {
            "task_summary": "Wrote a full technical design document and stack graph SVG for world studio object model.",
            "deliverable_type": "document",
            "completion_class": "governance",
            "completion_mode": "organization",
            "keywords": ["architecture", "world studio", "design doc", "svg", "object model"],
            "user_language": "zh-CN",
            "recent_quote_ids": [],
        }
        result = render_finish_quote(
            library,
            request,
            history_path=self.history_path,
            now=self.now,
        )
        self.assertEqual(result, {"status": "no_match"})

    def test_render_finish_quote_match_reason_tracks_final_selected_quote(self) -> None:
        library = [
            {
                "id": "q_engineering_build_101",
                "quote_original": "We shape architecture with patience and discipline.",
                "quote_display": {"en": "We shape architecture with patience and discipline."},
                "author": {"display": "Author A"},
                "source": {"title": "Source A"},
                "classification": {
                    "era_domains": ["engineering"],
                    "completion_modes": ["build"],
                    "subdomains": ["architecture"],
                    "keywords": ["architecture", "build", "system"],
                },
                "retrieval": {
                    "task_fit_hints": ["build-system", "stabilize-architecture"],
                    "brevity_score": 0.88,
                    "clarity_score": 0.95,
                    "library_score": 0.9,
                },
            },
            {
                "id": "q_engineering_build_102",
                "quote_original": "Build first, then refine with calm craft.",
                "quote_display": {"zh-CN": "先建成，再从容打磨。"},
                "author": {"display": "Author B"},
                "source": {"title": "Source B"},
                "classification": {
                    "era_domains": ["engineering"],
                    "completion_modes": ["build"],
                    "subdomains": ["systems"],
                    "keywords": ["build"],
                },
                "retrieval": {
                    "task_fit_hints": ["build-system"],
                    "brevity_score": 0.84,
                    "clarity_score": 0.91,
                    "library_score": 0.82,
                },
            },
        ]
        request = {
            "task_summary": "Completed architecture and system build delivery.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["architecture", "system", "build"],
            "user_language": "zh-CN",
            "recent_quote_ids": [],
        }
        result = render_finish_quote(
            library,
            request,
            history_path=self.history_path,
            now=self.now,
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["id"], "q_engineering_build_102")
        self.assertEqual(result["quote_text"], "先建成，再从容打磨。")
        self.assertEqual(result["match_reason"]["keyword_score"], 2.0)

    def test_render_finish_quote_avoids_recent_history_within_24_hours(self) -> None:
        history_records = [
            {
                "id": "q_engineering_build_001",
                "selected_at": (self.now - timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
            }
        ]
        self.history_path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in history_records),
            encoding="utf-8",
        )
        request = {
            "task_summary": "Completed the architecture build and finalized the design system.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["architecture", "design", "system"],
            "user_language": "en",
            "recent_quote_ids": [],
        }
        result = render_finish_quote(
            self.library,
            request,
            history_path=self.history_path,
            now=self.now,
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["id"], "q_engineering_build_002")

    def test_render_finish_quote_allows_repeat_when_only_recent_candidate_exists(self) -> None:
        history_records = [
            {
                "id": "q_engineering_build_001",
                "selected_at": (self.now - timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
            }
        ]
        self.history_path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in history_records),
            encoding="utf-8",
        )
        request = {
            "task_summary": "Implemented the architecture refactor and finished the system build.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["architecture", "refactor", "build", "system"],
            "user_language": "en",
            "recent_quote_ids": [],
        }
        result = render_finish_quote(
            [self.library[0]],
            request,
            history_path=self.history_path,
            now=self.now,
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["id"], "q_engineering_build_001")

    def test_render_finish_quote_prunes_stale_history_and_appends_new_selection(self) -> None:
        history_records = [
            {
                "id": "q_engineering_build_999",
                "selected_at": (self.now - timedelta(hours=30)).isoformat().replace("+00:00", "Z"),
            },
            {
                "id": "q_engineering_build_001",
                "selected_at": (self.now - timedelta(hours=3)).isoformat().replace("+00:00", "Z"),
            },
            {"id": "bad-record"},
        ]
        self.history_path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in history_records),
            encoding="utf-8",
        )
        request = {
            "task_summary": "Completed the architecture build and finalized the design system.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["architecture", "design", "system"],
            "user_language": "en",
            "recent_quote_ids": [],
        }
        result = render_finish_quote(
            self.library,
            request,
            history_path=self.history_path,
            now=self.now,
        )
        self.assertEqual(result["status"], "ok")

        persisted = [
            json.loads(line)
            for line in self.history_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertEqual([record["id"] for record in persisted], ["q_engineering_build_001", "q_engineering_build_002"])

    def test_render_finish_quote_falls_back_to_repo_cache_when_primary_history_path_is_unwritable(self) -> None:
        blocked_parent = Path(self.temp_dir.name) / "blocked-parent"
        blocked_parent.write_text("not a directory", encoding="utf-8")
        blocked_path = blocked_parent / "quote-history.jsonl"
        fallback_path = Path(self.temp_dir.name) / ".cache" / "civ-finish-quotes" / "quote-history.jsonl"
        request = {
            "task_summary": "Implemented a new build pipeline and finalized architecture updates.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["build", "pipeline", "architecture"],
            "user_language": "en",
            "recent_quote_ids": [],
        }
        with mock.patch.object(
            render_finish_quote_module,
            "_candidate_history_paths",
            return_value=[blocked_path, fallback_path],
        ):
            result = render_finish_quote(
                self.library,
                request,
                now=self.now,
            )
        self.assertEqual(result["status"], "ok")
        self.assertTrue(fallback_path.exists())

    def test_render_finish_quote_reads_recent_history_from_fallback_path(self) -> None:
        primary_path = Path(self.temp_dir.name) / "missing-primary" / "quote-history.jsonl"
        fallback_path = Path(self.temp_dir.name) / ".cache" / "civ-finish-quotes" / "quote-history.jsonl"
        fallback_path.parent.mkdir(parents=True, exist_ok=True)
        fallback_records = [
            {
                "id": "q_engineering_build_001",
                "selected_at": (self.now - timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
            }
        ]
        fallback_path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in fallback_records),
            encoding="utf-8",
        )
        request = {
            "task_summary": "Completed the architecture build and finalized the design system.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["architecture", "design", "system"],
            "user_language": "en",
            "recent_quote_ids": [],
        }
        with mock.patch.object(
            render_finish_quote_module,
            "_candidate_history_paths",
            return_value=[primary_path, fallback_path],
        ):
            result = render_finish_quote(
                self.library,
                request,
                now=self.now,
            )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["id"], "q_engineering_build_002")


if __name__ == "__main__":
    unittest.main()
