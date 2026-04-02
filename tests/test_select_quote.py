from __future__ import annotations

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from select_quote import select_quotes  # noqa: E402


class SelectQuoteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.library = [
            {
                "id": "q_engineering_build_001",
                "quote_original": "We shape our buildings; thereafter they shape us.",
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
                "quote_original": "The trick to having good ideas is to get more parts on the table.",
                "author": {"display": "Steven Johnson"},
                "source": {"title": "Where Good Ideas Come From"},
                "classification": {
                    "era_domains": ["engineering"],
                    "completion_modes": ["build"],
                    "subdomains": ["systems"],
                    "keywords": ["design", "ideas", "systems"],
                },
                "retrieval": {
                    "task_fit_hints": ["build-system", "design-structure"],
                    "brevity_score": 0.84,
                    "clarity_score": 0.92,
                    "library_score": 0.83,
                },
            },
            {
                "id": "q_science_breakthrough_001",
                "quote_original": "Science is made up of mistakes, but they are mistakes which lead little by little to the truth.",
                "author": {"display": "Jules Verne"},
                "source": {"title": "Journey to the Center of the Earth"},
                "classification": {
                    "era_domains": ["science"],
                    "completion_modes": ["breakthrough"],
                    "subdomains": ["science"],
                    "keywords": ["science", "truth", "experiment"],
                },
                "retrieval": {
                    "task_fit_hints": ["research-topic", "technical-discovery"],
                    "brevity_score": 0.82,
                    "clarity_score": 0.91,
                    "library_score": 0.87,
                },
            },
        ]

    def test_select_quotes_matches_domain_and_mode(self) -> None:
        request = {
            "task_summary": "Implemented the architecture refactor and finished the system build.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["architecture", "refactor", "build", "system"],
            "recent_quote_ids": [],
        }
        response = select_quotes(self.library, request)
        self.assertEqual(response["status"], "ok")
        self.assertEqual(response["candidates"][0]["id"], "q_engineering_build_001")

    def test_select_quotes_returns_no_match_for_irrelevant_request(self) -> None:
        request = {
            "task_summary": "Answered a quick greeting.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["hello"],
            "recent_quote_ids": [],
        }
        response = select_quotes(self.library, request)
        self.assertEqual(response["status"], "no_match")

    def test_recent_quote_penalty_changes_order(self) -> None:
        request = {
            "task_summary": "Completed the architecture build and finalized the design system.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["architecture", "design", "system"],
            "recent_quote_ids": ["q_engineering_build_001"],
        }
        response = select_quotes(self.library, request)
        self.assertEqual(response["status"], "ok")
        self.assertEqual(response["candidates"][0]["id"], "q_engineering_build_002")

    def test_select_quotes_prefers_fresh_candidate_within_recent_window(self) -> None:
        request = {
            "task_summary": "Implemented the architecture refactor and finished the system build.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["architecture", "refactor", "build", "system"],
            "recent_quote_ids": ["q_engineering_build_001"],
        }
        response = select_quotes(self.library, request)
        self.assertEqual(response["status"], "ok")
        self.assertEqual(response["candidates"][0]["id"], "q_engineering_build_002")
        self.assertTrue(response["profile"]["recent_avoidance_applied"])
        self.assertFalse(response["profile"]["recent_fallback_used"])

    def test_select_quotes_allows_recent_fallback_when_no_fresh_candidate_exists(self) -> None:
        library = [self.library[0]]
        request = {
            "task_summary": "Implemented the architecture refactor and finished the system build.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["architecture", "refactor", "build", "system"],
            "recent_quote_ids": ["q_engineering_build_001"],
        }
        response = select_quotes(library, request)
        self.assertEqual(response["status"], "ok")
        self.assertEqual(response["candidates"][0]["id"], "q_engineering_build_001")
        self.assertTrue(response["profile"]["recent_fallback_used"])

    def test_design_document_request_remaps_governance_to_engineering(self) -> None:
        library = [
            {
                "id": "q_governance_organization_031",
                "quote_original": "The white man will never be alone. Let him be just, and deal kindly with my people. For the dead are not powerless.",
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
            },
            {
                "id": "q_engineering_build_050",
                "quote_original": "Create with the heart; build with the mind.",
                "author": {"display": "Criss Jami"},
                "source": {"title": "Killosophy"},
                "classification": {
                    "era_domains": ["engineering"],
                    "completion_modes": ["build"],
                    "subdomains": ["architecture", "systems"],
                    "keywords": ["architecture", "design", "model", "system", "build"],
                },
                "retrieval": {
                    "task_fit_hints": ["build-system", "design-structure", "refactor-foundation"],
                    "brevity_score": 0.88,
                    "clarity_score": 0.95,
                    "library_score": 0.84,
                },
            },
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
        response = select_quotes(library, request)
        self.assertEqual(response["status"], "ok")
        self.assertEqual(response["candidates"][0]["id"], "q_engineering_build_050")
        self.assertTrue(response["profile"]["remapped"])

    def test_design_document_request_returns_no_match_when_only_high_risk_governance_exists(self) -> None:
        library = [
            {
                "id": "q_governance_organization_031",
                "quote_original": "The white man will never be alone. Let him be just, and deal kindly with my people. For the dead are not powerless.",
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
        response = select_quotes(library, request)
        self.assertEqual(response["status"], "no_match")

    def test_non_sensitive_task_filters_high_risk_candidates(self) -> None:
        library = [
            {
                "id": "q_engineering_build_700",
                "quote_original": "The white man must rebuild the system before peace returns.",
                "author": {"display": "Risk Author"},
                "source": {"title": "Risk Source"},
                "classification": {
                    "era_domains": ["engineering"],
                    "completion_modes": ["build"],
                    "subdomains": ["systems"],
                    "keywords": ["build", "system", "architecture"],
                },
                "retrieval": {
                    "task_fit_hints": ["build-system", "stabilize-architecture"],
                    "brevity_score": 0.9,
                    "clarity_score": 0.95,
                    "library_score": 0.9,
                },
            },
            {
                "id": "q_engineering_build_701",
                "quote_original": "Build with structure, refine with discipline.",
                "author": {"display": "Safe Author"},
                "source": {"title": "Safe Source"},
                "classification": {
                    "era_domains": ["engineering"],
                    "completion_modes": ["build"],
                    "subdomains": ["architecture"],
                    "keywords": ["build", "system", "architecture"],
                },
                "retrieval": {
                    "task_fit_hints": ["build-system", "stabilize-architecture"],
                    "brevity_score": 0.88,
                    "clarity_score": 0.94,
                    "library_score": 0.86,
                },
            },
        ]
        request = {
            "task_summary": "Completed architecture and system build for a production service.",
            "deliverable_type": "code",
            "completion_class": "engineering",
            "completion_mode": "build",
            "keywords": ["architecture", "system", "build"],
            "user_language": "en",
            "recent_quote_ids": [],
        }
        response = select_quotes(library, request)
        self.assertEqual(response["status"], "ok")
        self.assertEqual(response["candidates"][0]["id"], "q_engineering_build_701")
        self.assertIn({"id": "q_engineering_build_700", "reason": "high_risk_theme"}, response["rejected_candidates"])


if __name__ == "__main__":
    unittest.main()
