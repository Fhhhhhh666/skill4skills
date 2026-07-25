#!/usr/bin/env python3
"""Search skills.sh through its official API or public UI search endpoint."""

from __future__ import annotations

import os
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from search_common import (
    MAX_RESULTS,
    SearchError,
    deduplicate,
    get_json,
    get_text,
    html_to_text,
    normalize_record,
    run_cli,
)


SOURCE = "https://www.skills.sh/"
OFFICIAL_API = "https://skills.sh/api/v1/skills/search"
PUBLIC_API = "https://www.skills.sh/api/search"


def _search_payload(query):
    params = urllib.parse.urlencode({"q": query, "limit": MAX_RESULTS})
    token = os.getenv("VERCEL_OIDC_TOKEN")
    if token:
        try:
            payload = get_json(
                f"{OFFICIAL_API}?{params}",
                {"Authorization": f"Bearer {token}"},
            )
            data = payload.get("data")
            if isinstance(data, list):
                return data
        except SearchError:
            pass

    payload = get_json(f"{PUBLIC_API}?{params}")
    skills = payload.get("skills")
    if not isinstance(skills, list):
        raise SearchError("skills.sh response did not contain a skills list")
    return skills


def _detail_data(detail_url, _fallback_name):
    page = get_text(detail_url, timeout=5)
    text = html_to_text(page)
    description = ""
    summary_match = re.search(
        r"Summary\s+(.+?)(?:\s+SKILL\.md|\s+Related skills|\s+Installs)",
        text,
        re.DOTALL,
    )
    if summary_match:
        description = summary_match.group(1).strip()
    if not description:
        meta_match = re.search(
            r'<meta\s+name="description"\s+content="([^"]+)"', page, re.IGNORECASE
        )
        if meta_match:
            description = meta_match.group(1)

    stars = None
    stars_match = re.search(r"GitHub Stars\s+([\d,.]+[KkMm]?)", text)
    if stars_match:
        value = stars_match.group(1).replace(",", "")
        multiplier = 1
        if value[-1:].lower() == "k":
            multiplier, value = 1000, value[:-1]
        elif value[-1:].lower() == "m":
            multiplier, value = 1_000_000, value[:-1]
        try:
            stars = int(float(value) * multiplier)
        except ValueError:
            stars = None

    return description, stars


def _detail_url(item):
    if item.get("url"):
        return urllib.parse.urljoin(SOURCE, item["url"])
    identifier = item.get("id")
    if identifier:
        return urllib.parse.urljoin(SOURCE, identifier)
    source = item.get("source")
    skill = item.get("skillId") or item.get("slug") or item.get("name")
    if source and skill:
        return urllib.parse.urljoin(SOURCE, f"{source}/{skill}")
    return None


def search_skill(query: str) -> list[dict]:
    query = " ".join(query.split())
    if not query:
        return []

    items = _search_payload(query)[:MAX_RESULTS]
    detail_urls = [_detail_url(item) for item in items]
    with ThreadPoolExecutor(max_workers=MAX_RESULTS) as executor:
        detail_data = list(
            executor.map(_safe_detail_data, zip(detail_urls, items))
        )

    records = []
    for item, detail_url, details in zip(items, detail_urls, detail_data):
        detail_url = _detail_url(item)
        if not detail_url:
            continue
        description, stars = details
        description = item.get("description") or description
        if not description:
            continue
        records.append(
            normalize_record(
                name=item.get("name") or item.get("skillId") or item.get("slug"),
                description=item.get("description") or description,
                source=SOURCE,
                url=detail_url,
                updated_at=item.get("updatedAt"),
                stars=item.get("stars") if item.get("stars") is not None else stars,
                popularity=item.get("installs"),
                popularity_type="installs",
                skill_file=None,
            )
        )
    return deduplicate(records)


def _safe_detail_data(arguments):
    detail_url, item = arguments
    if not detail_url:
        return None, None
    try:
        return _detail_data(detail_url, item.get("name") or "")
    except SearchError:
        return None, None


if __name__ == "__main__":
    raise SystemExit(run_cli(search_skill))
