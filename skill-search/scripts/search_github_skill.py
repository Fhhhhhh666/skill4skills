#!/usr/bin/env python3
"""Search the public index in github.com/anbeime/skill."""

from __future__ import annotations

import os
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from search_common import (
    MAX_RESULTS,
    SearchError,
    deduplicate,
    get_json,
    github_repository,
    github_skill_file,
    lexical_score,
    normalize_record,
    run_cli,
    to_iso8601,
)


SOURCE = "https://github.com/anbeime/skill"
INDEX_URL = (
    "https://raw.githubusercontent.com/anbeime/skill/main/data/skills.json"
)


def _github_metadata(url, skill_file):
    repository = github_repository(url)
    if not repository:
        return None, None
    owner, name = repository
    try:
        info = get_json(f"https://api.github.com/repos/{owner}/{name}")
    except SearchError:
        return None, None
    stars = info.get("stargazers_count")

    updated_at = None
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if skill_file and token:
        parsed = urllib.parse.urlparse(skill_file)
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 5 and parts[2] == "blob":
            path = "/".join(parts[4:])
            params = urllib.parse.urlencode({"path": path, "per_page": 1})
            try:
                commits = get_json(
                    f"https://api.github.com/repos/{owner}/{name}/commits?{params}"
                )
                if isinstance(commits, list) and commits:
                    updated_at = (
                        commits[0]
                        .get("commit", {})
                        .get("committer", {})
                        .get("date")
                    )
            except SearchError:
                updated_at = None
    return stars, to_iso8601(updated_at)


def search_skill(query: str) -> list[dict]:
    query = " ".join(query.split())
    if not query:
        return []
    payload = get_json(INDEX_URL)
    items = payload.get("skills")
    if not isinstance(items, list):
        raise SearchError("anbeime/skill index did not contain a skills list")

    ranked = []
    for item in items:
        score = lexical_score(
            query,
            item.get("name"),
            item.get("description"),
            item.get("category"),
        )
        if score:
            ranked.append((score, item))
    ranked.sort(key=lambda entry: (-entry[0], entry[1].get("name", "").lower()))

    selected = ranked[:MAX_RESULTS]
    urls = [item.get("link") for _, item in selected]
    skill_files = [github_skill_file(url) for url in urls]
    with ThreadPoolExecutor(max_workers=MAX_RESULTS) as executor:
        metadata = list(executor.map(_metadata_pair, zip(urls, skill_files)))

    records = []
    for (_, item), url, skill_file, (stars, updated_at) in zip(
        selected, urls, skill_files, metadata
    ):
        records.append(
            normalize_record(
                name=item.get("name"),
                description=item.get("description"),
                source=SOURCE,
                url=url,
                updated_at=updated_at,
                stars=stars,
                skill_file=skill_file,
            )
        )
    return deduplicate(records)


def _metadata_pair(arguments):
    return _github_metadata(*arguments)


if __name__ == "__main__":
    raise SystemExit(run_cli(search_skill))
