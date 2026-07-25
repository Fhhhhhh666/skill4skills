#!/usr/bin/env python3
"""Deterministic tests for the five source-specific search scripts."""

from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = PROJECT_ROOT / "skill-search" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import search_agent_skills_md  # noqa: E402
import search_agentskills_me  # noqa: E402
import search_common  # noqa: E402
import search_github_skill  # noqa: E402
import search_skillsmp  # noqa: E402
import search_skillssh  # noqa: E402


def next_page(payload):
    encoded = json.dumps(payload, ensure_ascii=False)
    return f"<script>self.__next_f.push([1,{encoded}])</script>"


class SearchCommonTests(unittest.TestCase):
    def test_github_skill_file_and_schema_normalization(self):
        tree = "https://github.com/acme/repo/tree/main/skills/test"
        self.assertEqual(
            search_common.github_skill_file(tree),
            "https://github.com/acme/repo/blob/main/skills/test/SKILL.md",
        )
        record = search_common.normalize_record(
            name="test",
            description="A test Skill",
            source="https://example.com",
            url="https://example.com/skill/test",
            updated_at=1_700_000_000,
            stars="12",
            popularity="34",
            popularity_type="installs",
        )
        self.assertEqual(record["stars"], 12)
        self.assertEqual(record["popularity"], 34)
        self.assertEqual(record["updated_at"], "2023-11-14T22:13:20Z")

    def test_cli_error_uses_stderr_and_nonzero_exit(self):
        def fail(_query):
            raise search_common.SearchError("source unavailable")

        output = io.StringIO()
        with patch.object(sys, "argv", ["search.py", "test", "--json"]):
            with redirect_stderr(output):
                code = search_common.run_cli(fail)
        self.assertEqual(code, 2)
        self.assertIn("source unavailable", output.getvalue())

    def test_deduplication_prefers_skill_file_identity(self):
        first = search_common.normalize_record(
            name="one",
            description="First copy.",
            source="https://one.example",
            url="https://one.example/skill",
            skill_file="https://github.com/acme/repo/blob/main/skill/SKILL.md",
        )
        second = search_common.normalize_record(
            name="two",
            description="Second copy.",
            source="https://two.example",
            url="https://two.example/skill",
            skill_file="https://github.com/acme/repo/tree/main/skill",
        )
        self.assertEqual(len(search_common.deduplicate([first, second])), 1)


class SourceSearchTests(unittest.TestCase):
    def test_skillsmp_mapping(self):
        payload = {
            "success": True,
            "data": {
                "skills": [
                    {
                        "name": "academic-review",
                        "description": "Review academic papers.",
                        "skillUrl": "https://skillsmp.com/skills/academic-review",
                        "githubUrl": (
                            "https://github.com/acme/repo/tree/main/"
                            "skills/academic-review"
                        ),
                        "stars": 42,
                        "updatedAt": 1_700_000_000,
                    }
                ]
            },
        }
        with patch.object(search_skillsmp, "get_json", return_value=payload):
            results = search_skillsmp.search_skill("academic review")
        self.assertEqual(results[0]["stars"], 42)
        self.assertTrue(results[0]["skill_file"].endswith("/SKILL.md"))
        self.assertIsNone(results[0]["popularity"])

    def test_agent_skills_md_embedded_index(self):
        item = {
            "id": "acme/repo/paper-review",
            "repoId": "acme/repo",
            "name": "paper-review",
            "description": "Review academic papers.",
            "category": "Research",
            "tags": ["paper"],
            "authorName": "acme",
            "authorUrl": "https://github.com/acme",
            "authorAvatarUrl": "https://example.com/avatar",
            "createdAt": "$D2024-01-01T00:00:00Z",
            "updatedAt": "$D2024-02-01T00:00:00Z",
            "repoStars": 50,
            "repoForks": 2,
        }
        serialized = json.dumps(item, separators=(",", ":"))
        page = next_page(f'0:["data",{serialized},{serialized}]')
        with patch.object(
            search_agent_skills_md, "get_text", return_value=page
        ) as get_text_mock:
            with patch.object(
                search_agent_skills_md,
                "_safe_detail_skill_file",
                return_value=None,
            ) as detail_mock:
                results = search_agent_skills_md.search_skill("paper review")
        self.assertEqual(
            get_text_mock.call_args.args[0],
            "https://agent-skills.md/?q=paper+review",
        )
        detail_mock.assert_called_once()
        self.assertEqual(results[0]["name"], "paper-review")
        self.assertEqual(results[0]["stars"], 50)

    def test_skillssh_keeps_installs_separate(self):
        item = {
            "id": "acme/repo/paper-review",
            "skillId": "paper-review",
            "name": "paper-review",
            "source": "acme/repo",
            "installs": 500,
        }
        with patch.object(search_skillssh, "_search_payload", return_value=[item]):
            with patch.object(
                search_skillssh,
                "_safe_detail_data",
                return_value=("Review academic papers.", 40),
            ):
                results = search_skillssh.search_skill("paper review")
        self.assertEqual(results[0]["stars"], 40)
        self.assertEqual(results[0]["popularity"], 500)
        self.assertEqual(results[0]["popularity_type"], "installs")

    def test_agentskills_me_server_rendered_results(self):
        item = {
            "id": "abc",
            "name": "paper-review",
            "slug": "paper-review",
            "description": "Review academic papers.",
            "license": "$undefined",
            "compatibility": "$undefined",
            "source": {
                "repo": "acme/repo",
                "path": "skills/paper-review",
                "branch": "main",
                "url": (
                    "https://github.com/acme/repo/tree/main/"
                    "skills/paper-review"
                ),
            },
            "stars": 40,
            "installs": 500,
            "rank": "$undefined",
            "featured": False,
            "hasExtraFiles": False,
        }
        page = next_page(f'7:["results",{json.dumps(item, separators=(",", ":"))}]')
        with patch.object(search_agentskills_me, "get_text", return_value=page):
            results = search_agentskills_me.search_skill("paper review")
        self.assertEqual(results[0]["name"], "paper-review")
        self.assertTrue(results[0]["skill_file"].endswith("/SKILL.md"))

    def test_github_index_and_optional_metadata(self):
        payload = {
            "skills": [
                {
                    "name": "acme/paper-review",
                    "description": "Review academic papers.",
                    "link": (
                        "https://github.com/acme/repo/tree/main/"
                        "skills/paper-review"
                    ),
                    "category": "Research",
                    "source": "test",
                    "crawled_at": "2026-01-01T00:00:00Z",
                }
            ]
        }
        with patch.object(search_github_skill, "get_json", return_value=payload):
            with patch.object(
                search_github_skill,
                "_metadata_pair",
                return_value=(40, "2026-01-02T00:00:00Z"),
            ):
                results = search_github_skill.search_skill("paper review")
        self.assertEqual(results[0]["stars"], 40)
        self.assertEqual(results[0]["updated_at"], "2026-01-02T00:00:00Z")

    def test_empty_search_is_successful_empty_list(self):
        for module in (
            search_skillsmp,
            search_agent_skills_md,
            search_skillssh,
            search_agentskills_me,
            search_github_skill,
        ):
            self.assertEqual(module.search_skill(""), [])

    def test_invalid_source_shapes_raise_or_return_empty(self):
        with patch.object(search_skillsmp, "get_json", return_value={"success": True}):
            with self.assertRaises(search_common.SearchError):
                search_skillsmp.search_skill("paper")
        with patch.object(search_agent_skills_md, "get_text", return_value="<html/>"):
            with self.assertRaises(search_common.SearchError):
                search_agent_skills_md.search_skill("paper")
        with patch.object(search_skillssh, "get_json", return_value={}):
            with self.assertRaises(search_common.SearchError):
                search_skillssh.search_skill("paper")
        with patch.object(search_agentskills_me, "get_text", return_value="<html/>"):
            self.assertEqual(search_agentskills_me.search_skill("paper"), [])
        with patch.object(search_github_skill, "get_json", return_value={}):
            with self.assertRaises(search_common.SearchError):
                search_github_skill.search_skill("paper")


class WorkflowContractTests(unittest.TestCase):
    def test_skill_instructions_define_order_and_web_fallback(self):
        text = (PROJECT_ROOT / "skill-search" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        scripts = [
            "search_skillsmp.py",
            "search_agent_skills_md.py",
            "search_skillssh.py",
            "search_agentskills_me.py",
            "search_github_skill.py",
        ]
        positions = [text.index(script) for script in scripts]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("Never start with web search.", text)
        self.assertIn("fewer than ten unique candidates", text)
        self.assertIn("Never use `site:github.com`", text)
        self.assertIn("select no more than five", text.lower())

    def test_output_schema_requires_unified_bilingual_templates(self):
        skill = (PROJECT_ROOT / "skill-search" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        schema = (
            PROJECT_ROOT / "skill-search" / "references" / "output-schema.md"
        ).read_text(encoding="utf-8")
        for heading in ("## Chinese template", "## English template"):
            self.assertIn(heading, schema)
        self.assertNotIn("## Chinese Local template", schema)
        self.assertNotIn("## Chinese Remote template", schema)
        self.assertNotIn("## English Local template", schema)
        self.assertNotIn("## English Remote template", schema)
        self.assertIn("Preserve every heading, field, table column", schema)
        self.assertIn("never render both", schema)
        self.assertIn(
            "- **使用方法：**\n\n```text\n$[SKILL_NAME] [CONCRETE_REQUEST]\n```",
            schema,
        )
        self.assertIn(
            "- **Usage:**\n\n```text\n$[SKILL_NAME] [CONCRETE_REQUEST]\n```",
            schema,
        )
        self.assertIn("independent fenced `text` code block", schema)
        self.assertIn("fixed Chinese or English unified template", skill)
        self.assertIn("must use the same headings, fields", skill)
        self.assertIn("exactly once", skill)


if __name__ == "__main__":
    unittest.main()
