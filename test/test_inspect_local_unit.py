#!/usr/bin/env python3
"""Deterministic tests for the local content inspection script."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = PROJECT_ROOT / "skill-search" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import inspect_local  # noqa: E402


SKILL_TEXT = """---
name: test-skill
description: Create a deterministic local test artifact.
---

# Test Skill

## Workflow

1. Return a deterministic result.
"""


class InspectLocalTests(unittest.TestCase):
    def test_reads_selected_folder_without_scoring(self):
        with tempfile.TemporaryDirectory() as directory:
            skill_folder = Path(directory) / "test-skill"
            skill_folder.mkdir()
            (skill_folder / "SKILL.md").write_text(SKILL_TEXT, encoding="utf-8")

            result = inspect_local.inspect_local_sources([str(skill_folder)])

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["fetched_count"], 1)
        self.assertEqual(result["results"][0]["content"], SKILL_TEXT)
        self.assertNotIn("lexical_score", result["results"][0])

    def test_recursively_finds_skill_at_depth_three(self):
        with tempfile.TemporaryDirectory() as directory:
            selected_folder = Path(directory) / "selected"
            nested_skill = selected_folder / "one" / "two" / "test-skill"
            nested_skill.mkdir(parents=True)
            (nested_skill / "SKILL.md").write_text(SKILL_TEXT, encoding="utf-8")

            result = inspect_local.inspect_local_sources([str(selected_folder)])

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["results"][0]["name"], "test-skill")

    def test_does_not_search_below_depth_three(self):
        with tempfile.TemporaryDirectory() as directory:
            selected_folder = Path(directory) / "selected"
            nested_skill = selected_folder / "one" / "two" / "three" / "test-skill"
            nested_skill.mkdir(parents=True)
            (nested_skill / "SKILL.md").write_text(SKILL_TEXT, encoding="utf-8")

            result = inspect_local.inspect_local_sources([str(selected_folder)])

        self.assertEqual(result["status"], "error")
        self.assertEqual(result["errors"][0]["code"], "E_NO_SKILLS")

    def test_accepts_direct_skill_file_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            skill_folder = Path(directory) / "test-skill"
            skill_folder.mkdir()
            skill_file = skill_folder / "SKILL.md"
            skill_file.write_text(SKILL_TEXT, encoding="utf-8")

            result = inspect_local.inspect_local_sources(
                [str(skill_folder), str(skill_file)]
            )

        self.assertEqual(result["fetched_count"], 1)

    def test_rejects_more_than_ten_sources(self):
        result = inspect_local.inspect_local_sources(["missing"] * 11)
        self.assertEqual(result["errors"][0]["code"], "E_TOO_MANY_SOURCES")


if __name__ == "__main__":
    unittest.main()
