from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build_quote_library import merge_existing_enrichments, select_approved_candidates  # noqa: E402
from quote_library import build_candidate  # noqa: E402


class BuildQuoteLibraryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.rows = [
            {
                "quote": "Science, my boy, is made up of mistakes, but they are mistakes which it is useful to make, because they lead little by little to the truth.",
                "author": "Jules Verne, Journey to the Center of the Earth",
                "category": "science, truth, experimentation",
            },
            {
                "quote": "Every great building once begun as a building plan. That means, sitting in that building plan on the table is a mighty structure not yet seen.",
                "author": "Israelmore Ayivor, Shaping the dream",
                "category": "building, construction, dreams",
            },
            {
                "quote": "A government has as much of a duty to avoid war as a ship's captain has to avoid a shipwreck.",
                "author": "Guy de Maupassant, Collected Stories of Guy De Maupassant",
                "category": "government, peace, responsibility",
            },
            {
                "quote": "Writing is easy. All you have to do is cross out the wrong words.",
                "author": "Mark Twain, Mark Twain's Notebook",
                "category": "writing, books",
            },
        ]
        self.author_counts = Counter()
        self.source_counts = Counter()
        for row in self.rows:
            author, source = row["author"].split(", ", 1)
            self.author_counts[author.lower()] += 1
            self.source_counts[source.lower()] += 1

    def test_build_candidate_rejects_noisy_sources(self) -> None:
        candidate = build_candidate(self.rows[1], self.author_counts, self.source_counts)
        self.assertIsNone(candidate)

    def test_build_candidate_rejects_normalized_noisy_author(self) -> None:
        noisy_row = {
            "quote": "Books are mirrors: you only see in them what you already have inside you.",
            "author": "Carlos Ruiz Zafón, The Shadow of the Wind",
            "category": "books, literature, insight",
        }
        # Force a known-noisy normalized author to ensure normalization-based
        # blacklist matching is applied.
        noisy_row["author"] = "Sierra D. Waters, Fictional Anthology"
        author_counts = Counter({"sierra d. waters": 5})
        source_counts = Counter({"fictional anthology": 5})
        candidate = build_candidate(noisy_row, author_counts, source_counts)
        self.assertIsNone(candidate)

    def test_build_candidate_accepts_science_quote(self) -> None:
        candidate = build_candidate(self.rows[0], self.author_counts, self.source_counts)
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["classification"]["era_domains"][0], "science")
        self.assertIn("breakthrough", candidate["classification"]["completion_modes"])

    def test_select_approved_candidates_assigns_runtime_ids(self) -> None:
        raw_candidates = []
        for row in (self.rows[0], self.rows[2], self.rows[3]):
            candidate = build_candidate(row, self.author_counts, self.source_counts)
            self.assertIsNotNone(candidate)
            raw_candidates.append(candidate)

        approved = select_approved_candidates(raw_candidates, target_size=3)
        self.assertTrue(all(candidate["id"].startswith("q_") for candidate in approved))
        self.assertTrue(all(candidate["provenance"]["review_status"] == "approved" for candidate in approved))

    def test_select_approved_candidates_enforces_quality_floor(self) -> None:
        low_brevity_candidate = {
            "id": "",
            "quote_original": "x" * 220,
            "author": {"display": "Test Author", "normalized": "test-author"},
            "source": {"title": "Test Source"},
            "classification": {"era_domains": ["engineering"], "completion_modes": ["build"]},
            "retrieval": {"library_score": 0.9, "brevity_score": 0.1, "clarity_score": 0.9},
            "provenance": {"review_status": "pending"},
            "curation": {"score": 10.0},
        }
        good_candidate = {
            "id": "",
            "quote_original": "We build systems to serve people, and then improve them with discipline.",
            "author": {"display": "Good Author", "normalized": "good-author"},
            "source": {"title": "Good Source"},
            "classification": {"era_domains": ["engineering"], "completion_modes": ["build"]},
            "retrieval": {"library_score": 0.9, "brevity_score": 0.8, "clarity_score": 0.95},
            "provenance": {"review_status": "pending"},
            "curation": {"score": 12.0},
        }
        approved = select_approved_candidates([low_brevity_candidate, good_candidate], target_size=2)
        self.assertEqual(len(approved), 1)
        self.assertEqual(approved[0]["author"]["normalized"], "good-author")

    def test_merge_existing_enrichments_preserves_civ_and_display_fields(self) -> None:
        approved_candidates = [
            {
                "id": "q_engineering_build_001",
                "quote_original": "We shape our buildings; thereafter they shape us.",
                "author": {"display": "Winston Churchill", "normalized": "winston-churchill"},
                "quote_display": {"en": "We shape our buildings; thereafter they shape us."},
            }
        ]
        existing_records = [
            {
                "id": "q_engineering_build_001",
                "quote_original": "We shape our buildings; thereafter they shape us.",
                "author": {"display": "Winston Churchill", "normalized": "winston-churchill"},
                "quote_display": {
                    "en": "We shape our buildings; thereafter they shape us.",
                    "zh-CN": "我们塑造建筑，随后建筑也塑造我们。",
                },
            },
            {
                "id": "q_civ_engineering_build_001",
                "quote_original": "轮子有时候转得慢，但它也是在转。",
                "author": {"display": "洛恩 迈克尔斯", "normalized": "unknown"},
                "quote_display": {"zh-CN": "轮子有时候转得慢，但它也是在转。"},
            },
        ]

        merged = merge_existing_enrichments(approved_candidates, existing_records)
        self.assertEqual(len(merged), 2)
        self.assertEqual(
            merged[0]["quote_display"]["zh-CN"],
            "我们塑造建筑，随后建筑也塑造我们。",
        )
        self.assertTrue(any(record["id"].startswith("q_civ_") for record in merged))


if __name__ == "__main__":
    unittest.main()
