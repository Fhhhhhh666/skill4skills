#!/usr/bin/env python3
"""Search SkillsMP through its public keyword-search API."""

from __future__ import annotations

import urllib.parse

from search_common import (
    MAX_RESULTS,
    SearchError,
    deduplicate,
    get_json,
    github_skill_file,
    normalize_record,
    run_cli,
)


SOURCE = "https://skillsmp.com/zh"
SEARCH_API = "https://skillsmp.com/api/v1/skills/search"


def search_skill(query: str) -> list[dict]:
    query = " ".join(query.split())
    if not query:
        return []
    params = urllib.parse.urlencode(
        {"q": query, "limit": MAX_RESULTS, "sortBy": "stars"}
    )
    payload = get_json(f"{SEARCH_API}?{params}")
    if not payload.get("success"):
        error = payload.get("error") or {}
        raise SearchError(error.get("message") or "SkillsMP search failed")

    items = payload.get("data", {}).get("skills")
    if not isinstance(items, list):
        raise SearchError("SkillsMP response did not contain a skills list")

    records = []
    for item in items:
        github_url = item.get("githubUrl")
        records.append(
            normalize_record(
                name=item.get("name"),
                description=item.get("description"),
                source=SOURCE,
                url=item.get("skillUrl"),
                updated_at=item.get("updatedAt"),
                stars=item.get("stars"),
                skill_file=github_skill_file(github_url),
            )
        )
    return deduplicate(records)


if __name__ == "__main__":
    raise SystemExit(run_cli(search_skill))
