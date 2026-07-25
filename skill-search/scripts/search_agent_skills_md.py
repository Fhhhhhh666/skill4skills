#!/usr/bin/env python3
"""Search the public index embedded in agent-skills.md."""

from __future__ import annotations

import json
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from search_common import (
    MAX_RESULTS,
    SearchError,
    decode_next_payloads,
    deduplicate,
    get_text,
    github_skill_file,
    normalize_record,
    run_cli,
)


SOURCE = "https://agent-skills.md/"


def _records_from_index(page):
    payload = decode_next_payloads(page)
    pattern = re.compile(
        r'(\{"id":"[^"]+","repoId":.*?"repoForks":\d+\})',
        re.DOTALL,
    )
    records = []
    for match in pattern.finditer(payload):
        try:
            item = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and item.get("id") and item.get("description"):
            records.append(item)
    return records


def _detail_skill_file(detail_url):
    page = get_text(detail_url, timeout=5)
    repository_matches = re.findall(
        r"https://github\.com/[^/\s\"'<]+/[^/\s\"'<]+"
        r"(?:/tree/[^/\s\"'<]+/[^\"'<\s]+)?",
        page,
    )
    for repository_match in repository_matches:
        candidate = repository_match.rstrip(".,)")
        exact = github_skill_file(candidate)
        if exact:
            return exact

    path_match = re.search(r"([A-Za-z0-9_.\-/]+/SKILL\.md)", page)
    repository = next(
        (
            match.rstrip(".,)")
            for match in repository_matches
            if "/tree/" in match
        ),
        repository_matches[-1].rstrip(".,)") if repository_matches else None,
    )
    if path_match and repository:
        parsed = urllib.parse.urlparse(repository)
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 2:
            branch = "HEAD"
            if len(parts) >= 4 and parts[2] == "tree":
                branch = parts[3]
            return (
                f"https://github.com/{parts[0]}/{parts[1]}/blob/"
                f"{branch}/{path_match.group(1).lstrip('/')}"
            )
    return None


def search_skill(query: str) -> list[dict]:
    query = " ".join(query.split())
    if not query:
        return []
    search_url = f"{SOURCE}?{urllib.parse.urlencode({'q': query})}"
    items = _records_from_index(get_text(search_url))
    if not items:
        raise SearchError("agent-skills.md index could not be parsed")

    unique_items = []
    seen_ids = set()
    for item in items:
        identity = item.get("id")
        if identity in seen_ids:
            continue
        seen_ids.add(identity)
        unique_items.append(item)
        if len(unique_items) >= MAX_RESULTS:
            break

    selected = unique_items
    detail_urls = [
        urllib.parse.urljoin(SOURCE, f"skills/{item['id']}")
        for item in selected
    ]
    with ThreadPoolExecutor(max_workers=MAX_RESULTS) as executor:
        skill_files = list(executor.map(_safe_detail_skill_file, detail_urls))

    results = []
    for item, detail_url, skill_file in zip(selected, detail_urls, skill_files):
        results.append(
            normalize_record(
                name=item.get("name"),
                description=item.get("description"),
                source=SOURCE,
                url=detail_url,
                updated_at=item.get("updatedAt"),
                stars=item.get("repoStars"),
                skill_file=skill_file,
            )
        )
    return deduplicate(results)


def _safe_detail_skill_file(detail_url):
    try:
        return _detail_skill_file(detail_url)
    except SearchError:
        return None


if __name__ == "__main__":
    raise SystemExit(run_cli(search_skill))
