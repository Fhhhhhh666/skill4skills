#!/usr/bin/env python3
"""Shared helpers for source-specific Agent Skill discovery scripts."""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import PurePosixPath


MAX_RESULTS = 10
MAX_BYTES = 6_000_000
TIMEOUT = 15
USER_AGENT = "skill4skills/1.0"


class SearchError(RuntimeError):
    """A source could not complete its search operation."""


def remove_prefix(value, prefix):
    return value[len(prefix) :] if value.startswith(prefix) else value


def remove_suffix(value, suffix):
    return value[: -len(suffix)] if suffix and value.endswith(suffix) else value


def get_text(url, accept="text/html,application/json", headers=None, timeout=TIMEOUT):
    request_headers = {"User-Agent": USER_AGENT, "Accept": accept}
    if headers:
        request_headers.update(headers)

    host = urllib.parse.urlparse(url).netloc.lower()
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if token and host == "api.github.com":
        request_headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(url, headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise SearchError(f"Response exceeded {MAX_BYTES} bytes: {url}")
            charset = response.headers.get_content_charset() or "utf-8"
            return raw.decode(charset, errors="replace")
    except urllib.error.HTTPError as error:
        raise SearchError(
            f"HTTP {error.code} from {host or url}: {error.reason}"
        ) from error
    except (OSError, TimeoutError, urllib.error.URLError) as error:
        raise SearchError(f"Could not read {url}: {error}") from error


def get_json(url, headers=None, timeout=TIMEOUT):
    try:
        return json.loads(get_text(url, "application/json", headers, timeout))
    except json.JSONDecodeError as error:
        raise SearchError(f"Invalid JSON returned by {url}: {error}") from error


def to_iso8601(value):
    if value is None or value == "" or value == "$undefined":
        return None
    if isinstance(value, (int, float)):
        try:
            return (
                dt.datetime.fromtimestamp(value, tz=dt.timezone.utc)
                .isoformat()
                .replace("+00:00", "Z")
            )
        except (OverflowError, OSError, ValueError):
            return None

    text = str(value).strip()
    if text.startswith("$D"):
        text = text[2:]
    if not text:
        return None
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def as_nonnegative_int(value):
    if value is None or value == "" or value == "$undefined":
        return None
    try:
        result = int(value)
    except (TypeError, ValueError):
        return None
    return result if result >= 0 else None


def github_skill_file(url):
    """Return an exact GitHub SKILL.md URL when the source path is unambiguous."""
    if not url:
        return None
    parsed = urllib.parse.urlparse(url)
    parts = [urllib.parse.unquote(part) for part in parsed.path.split("/") if part]
    host = parsed.netloc.lower()

    if host == "raw.githubusercontent.com":
        if len(parts) >= 4 and PurePosixPath(parts[-1]).name == "SKILL.md":
            return url
        return None

    if host not in {"github.com", "www.github.com"} or len(parts) < 2:
        return None
    owner, repository = parts[:2]
    repository = remove_suffix(repository, ".git")

    if len(parts) >= 5 and parts[2] == "blob":
        if PurePosixPath(parts[-1]).name == "SKILL.md":
            return (
                f"https://github.com/{owner}/{repository}/blob/"
                + "/".join(parts[3:])
            )
        return None

    if len(parts) >= 4 and parts[2] == "tree":
        ref = parts[3]
        path = "/".join(parts[4:]).rstrip("/")
        if not path:
            return None
        if PurePosixPath(path).name == "SKILL.md":
            return f"https://github.com/{owner}/{repository}/blob/{ref}/{path}"
        return (
            f"https://github.com/{owner}/{repository}/blob/{ref}/"
            f"{path}/SKILL.md"
        )
    return None


def github_repository(url):
    if not url:
        return None
    parsed = urllib.parse.urlparse(url)
    if parsed.netloc.lower() not in {
        "github.com",
        "www.github.com",
        "raw.githubusercontent.com",
    }:
        return None
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        return None
    return parts[0], remove_suffix(parts[1], ".git")


def normalize_record(
    *,
    name,
    description,
    source,
    url,
    updated_at=None,
    stars=None,
    popularity=None,
    popularity_type=None,
    skill_file=None,
):
    record = {
        "name": str(name or "").strip(),
        "description": " ".join(str(description or "").split()),
        "source": str(source or "").strip(),
        "url": str(url or "").strip(),
        "updated_at": to_iso8601(updated_at),
        "stars": as_nonnegative_int(stars),
        "popularity": as_nonnegative_int(popularity),
        "popularity_type": (
            str(popularity_type).strip() if popularity_type else None
        ),
        "skill_file": str(skill_file).strip() if skill_file else None,
    }
    if not record["name"] or not record["description"] or not record["url"]:
        return None
    parsed = urllib.parse.urlparse(record["url"])
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    if record["skill_file"]:
        skill_parsed = urllib.parse.urlparse(record["skill_file"])
        if skill_parsed.scheme not in {"http", "https"} or not skill_parsed.netloc:
            record["skill_file"] = None
    return record


def candidate_key(record):
    target = record.get("skill_file") or record.get("url") or ""
    parsed = urllib.parse.urlparse(target)
    host = remove_prefix(parsed.netloc.lower(), "www.")
    path = urllib.parse.unquote(parsed.path).rstrip("/").lower()
    if host in {"github.com", "raw.githubusercontent.com"}:
        path = path.replace("/blob/", "/").replace("/tree/", "/")
        path = remove_suffix(path, "/skill.md")
    return host, path


def deduplicate(records, limit=MAX_RESULTS):
    results = []
    seen = set()
    for record in records:
        if not record:
            continue
        key = candidate_key(record)
        if key in seen:
            continue
        seen.add(key)
        results.append(record)
        if len(results) >= limit:
            break
    return results


def tokens(text):
    return re.findall(r"[a-z0-9][a-z0-9+.#_-]*|[\u3400-\u9fff]+", text.lower())


def lexical_score(query, *fields):
    query_text = " ".join(query.lower().split())
    content = " ".join(str(field or "").lower() for field in fields)
    query_tokens = list(dict.fromkeys(tokens(query_text)))
    if not query_tokens:
        return 0
    matched = sum(token in content for token in query_tokens)
    if not matched:
        return 0
    score = matched * 10
    if query_text and query_text in content:
        score += 50
    if all(token in content for token in query_tokens):
        score += 20
    return score


def decode_next_payloads(page):
    """Decode string payloads embedded in Next.js self.__next_f calls."""
    payloads = []
    pattern = re.compile(
        r'self\.__next_f\.push\(\[1,"((?:\\.|[^"\\])*)"\]\)</script>',
        re.DOTALL,
    )
    for match in pattern.finditer(page):
        try:
            payloads.append(json.loads(f'"{match.group(1)}"'))
        except json.JSONDecodeError:
            continue
    return "\n".join(payloads)


def html_to_text(value):
    without_scripts = re.sub(
        r"(?is)<(?:script|style).*?>.*?</(?:script|style)>", " ", value
    )
    without_tags = re.sub(r"(?s)<[^>]+>", " ", without_scripts)
    return " ".join(html.unescape(without_tags).split())


def run_cli(search_function):
    parser = argparse.ArgumentParser()
    parser.add_argument("query", help="Concise Skill search query")
    parser.add_argument("--json", action="store_true")
    arguments = parser.parse_args()
    try:
        results = search_function(arguments.query)
    except SearchError as error:
        print(str(error), file=sys.stderr)
        return 2

    if arguments.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for index, item in enumerate(results, 1):
            print(f"{index}. {item['name']} - {item['description']}")
            print(f"   {item['skill_file'] or item['url']}")
    return 0
