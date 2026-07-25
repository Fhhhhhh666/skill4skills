#!/usr/bin/env python3
"""Deterministic tests for inspect_remote.py without external network access."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = PROJECT_ROOT / "skill-search" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import inspect_remote  # noqa: E402


SKILL_TEXT = """---
name: test-skill
description: Create a deterministic test artifact. Use for remote inspection tests.
---

# Test Skill

## Workflow

1. Return a deterministic result.
"""


class FixtureHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    activity_lock = threading.Lock()
    active_requests = 0
    peak_active_requests = 0

    @classmethod
    def reset_activity(cls):
        with cls.activity_lock:
            cls.active_requests = 0
            cls.peak_active_requests = 0

    def do_GET(self):
        with self.activity_lock:
            type(self).active_requests += 1
            type(self).peak_active_requests = max(
                type(self).peak_active_requests,
                type(self).active_requests,
            )
        try:
            if self.path == "/test-skill/SKILL.md":
                body = SKILL_TEXT.encode("utf-8")
                content_type = "text/plain"
            elif self.path == "/second-skill/SKILL.md":
                body = SKILL_TEXT.replace(
                    "name: test-skill", "name: second-skill"
                ).encode("utf-8")
                content_type = "text/plain"
            elif self.path.startswith("/slow-") and self.path.endswith("/SKILL.md"):
                time.sleep(0.3)
                name = self.path.split("/")[1]
                body = SKILL_TEXT.replace(
                    "name: test-skill", f"name: {name}"
                ).encode("utf-8")
                content_type = "text/plain"
            elif self.path == "/hang/SKILL.md":
                body = SKILL_TEXT.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                time.sleep(2)
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass
                return
            elif self.path == "/catalog":
                body = b'<a href="/test-skill/SKILL.md">Skill</a>'
                content_type = "text/html"
            elif self.path == "/catalog-multi":
                body = (
                    b'<a href="/test-skill/SKILL.md">First</a>'
                    b'<a href="/second-skill/SKILL.md">Second</a>'
                )
                content_type = "text/html"
            elif self.path == "/empty":
                body = b"<html><body>Search with JavaScript</body></html>"
                content_type = "text/html"
            else:
                self.send_error(404)
                return

            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        finally:
            with self.activity_lock:
                type(self).active_requests -= 1

    def log_message(self, format, *arguments):
        return


class InspectRemoteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()

    def test_github_url_routing(self):
        root = inspect_remote.parse_github_source("https://github.com/acme/repo")
        tree = inspect_remote.parse_github_source(
            "https://github.com/acme/repo/tree/main/path/to/skills"
        )
        blob = inspect_remote.parse_github_source(
            "https://github.com/acme/repo/blob/main/path/SKILL.md"
        )
        raw = inspect_remote.parse_github_source(
            "https://raw.githubusercontent.com/acme/repo/main/path/SKILL.md"
        )
        self.assertEqual((root.kind, root.ref, root.path), ("repository", "", ""))
        self.assertEqual((tree.kind, tree.ref, tree.path), ("tree", "main", "path/to/skills"))
        self.assertEqual((blob.kind, blob.ref, blob.path), ("blob", "main", "path/SKILL.md"))
        self.assertEqual((raw.kind, raw.ref, raw.path), ("blob", "main", "path/SKILL.md"))

    def test_github_subtree_is_scoped(self):
        tree = {
            "tree": [
                {"type": "blob", "path": "selected/test-skill/SKILL.md"},
                {"type": "blob", "path": "outside/other-skill/SKILL.md"},
            ]
        }

        def fake_get(url, accept="application/vnd.github+json", deadline=None):
            if "/git/trees/main" in url:
                return json.dumps(tree).encode("utf-8")
            if "selected/test-skill/SKILL.md" in url:
                return SKILL_TEXT.encode("utf-8")
            raise AssertionError(f"unexpected URL: {url}")

        with patch.object(inspect_remote, "get", side_effect=fake_get):
            result = inspect_remote.inspect_url(
                "https://github.com/acme/repo/tree/main/selected"
            )
        self.assertEqual([item["name"] for item in result["results"]], ["test-skill"])
        self.assertEqual(result["results"][0]["content"], SKILL_TEXT)
        self.assertNotIn("lexical_score", result["results"][0])

    def test_exact_github_skill_uses_single_raw_request(self):
        requested = []

        def fake_get(url, accept="application/vnd.github+json", deadline=None):
            requested.append(url)
            return SKILL_TEXT.encode("utf-8")

        with patch.object(inspect_remote, "get", side_effect=fake_get):
            result = inspect_remote.inspect_url(
                "https://github.com/acme/repo/blob/main/path/SKILL.md"
            )
        self.assertEqual(result["fetched_count"], 1)
        self.assertEqual(
            requested,
            [
                "https://raw.githubusercontent.com/"
                "acme/repo/main/path/SKILL.md"
            ],
        )

    def test_direct_page_catalog_dedup_and_partial_error(self):
        direct = f"{self.base}/test-skill/SKILL.md"
        catalog = f"{self.base}/catalog"
        result = inspect_remote.inspect_urls([direct, catalog, "not-a-url"])
        self.assertEqual(result["status"], "ok")
        self.assertEqual([item["name"] for item in result["results"]], ["test-skill"])
        self.assertEqual(result["errors"][0]["code"], "E_URL_UNSUPPORTED")

    def test_dynamic_page_requires_agent_discovery(self):
        result = inspect_remote.inspect_url(f"{self.base}/empty")
        self.assertEqual(result["errors"][0]["code"], "E_DISCOVERY_REQUIRED")

    def test_concurrent_inspection_records_phase_timings(self):
        FixtureHandler.reset_activity()
        urls = [
            f"{self.base}/slow-{index}/SKILL.md"
            for index in range(5)
        ]
        result = inspect_remote.inspect_urls(
            urls,
            max_workers=5,
            source_budget=4,
            startup_grace=1,
        )
        self.assertEqual(result["fetched_count"], 5)
        self.assertGreaterEqual(FixtureHandler.peak_active_requests, 2)
        self.assertEqual(result["execution"]["max_workers"], 5)
        self.assertEqual(len(result["network_timings"]), 5)
        for timing in result["network_timings"]:
            self.assertIsInstance(timing["dns_ms"], float)
            self.assertIsInstance(timing["connect_ms"], float)
            self.assertIsInstance(timing["first_byte_ms"], float)
            self.assertIsInstance(timing["download_ms"], float)
            self.assertEqual(timing["stage"], "complete")
            self.assertFalse(timing["timed_out"])

    def test_static_catalog_reuses_connection(self):
        result = inspect_remote.inspect_urls(
            [f"{self.base}/catalog-multi"],
            max_workers=3,
        )
        self.assertEqual(result["fetched_count"], 2)
        timings = result["network_timings"]
        self.assertEqual(len(timings), 3)
        self.assertFalse(timings[0]["connection_reused"])
        self.assertTrue(timings[1]["connection_reused"])
        self.assertTrue(timings[2]["connection_reused"])

    def test_hard_deadline_reports_network_stage(self):
        started = time.monotonic()
        result = inspect_remote.inspect_urls(
            [f"{self.base}/hang/SKILL.md"],
            max_workers=3,
            source_budget=0.25,
            startup_grace=0.5,
        )
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 1.5)
        self.assertEqual(result["status"], "error")
        self.assertIn("hard deadline exceeded", result["errors"][0]["message"])
        self.assertIn("download", result["errors"][0]["message"])
        self.assertTrue(result["network_timings"][-1]["timed_out"])
        self.assertEqual(result["network_timings"][-1]["stage"], "download")

    def test_dynamic_budget_scales_with_concurrency_waves(self):
        one_wave = inspect_remote.dynamic_total_budget(5, 5)
        two_waves = inspect_remote.dynamic_total_budget(10, 5)
        self.assertGreater(two_waves, one_wave)

    def test_auth_and_network_failures(self):
        auth_error = urllib.error.HTTPError(
            "https://example.com/SKILL.md", 403, "Forbidden", {}, None
        )
        with patch.object(inspect_remote, "get", side_effect=auth_error):
            auth = inspect_remote.inspect_url("https://example.com/SKILL.md")
        with patch.object(
            inspect_remote,
            "get",
            side_effect=urllib.error.URLError("timed out"),
        ):
            network = inspect_remote.inspect_url("https://example.com/SKILL.md")
        self.assertEqual(auth["errors"][0]["code"], "E_AUTH")
        self.assertEqual(network["errors"][0]["code"], "E_NETWORK")

    def test_cli_requires_url(self):
        completed = subprocess.run(
            [sys.executable, str(SCRIPTS / "inspect_remote.py"), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 2)
        self.assertIn("required: --url", completed.stderr)


if __name__ == "__main__":
    unittest.main()
