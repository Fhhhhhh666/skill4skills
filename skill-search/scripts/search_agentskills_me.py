#!/usr/bin/env python3
"""Search agentskills.me through its public server-rendered search page."""

from __future__ import annotations

import json
import re
import urllib.parse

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


SOURCE = "https://agentskills.me/"


def _records_from_search(page):
    payload = decode_next_payloads(page)
    pattern = re.compile(
        r'(\{"id":"[^"]+","name":.*?"hasExtraFiles":(?:true|false)\})',
        re.DOTALL,
    )
    records = []
    for match in pattern.finditer(payload):
        try:
            item = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and item.get("slug") and item.get("description"):
            records.append(item)
    return records


def search_skill(query: str) -> list[dict]:
    query = " ".join(query.split())
    if not query:
        return []
    params = urllib.parse.urlencode({"q": query})
    items = _records_from_search(get_text(f"{SOURCE}search?{params}"))
    if not items:
        return []

    records = []
    for item in items[:MAX_RESULTS]:
        source_data = item.get("source") or {}
        github_url = source_data.get("url")
        detail_url = urllib.parse.urljoin(SOURCE, f"skill/{item['slug']}")
        records.append(
            normalize_record(
                name=item.get("name") or item.get("slug"),
                description=item.get("description"),
                source=SOURCE,
                url=detail_url,
                updated_at=item.get("updatedAt"),
                stars=item.get("stars"),
                popularity=item.get("installs"),
                popularity_type="installs",
                skill_file=github_skill_file(github_url),
            )
        )
    return deduplicate(records)


if __name__ == "__main__":
    raise SystemExit(run_cli(search_skill))
