#!/usr/bin/env python3
"""Read explicitly selected remote Agent Skill sources without ranking them."""

from __future__ import annotations

import argparse
import html.parser
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import PurePosixPath

from inspect_local import parse_skill_content


MAX_BYTES = 1_000_000
MAX_SOURCES = 10
MAX_RESULTS = 10
MAX_LINK_TARGETS = 20
TIMEOUT = 5
SOURCE_TIME_BUDGET = 10
TOTAL_TIME_BUDGET = 30


class Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag.lower() == "a" and href:
            self.items.append(href)


@dataclass(frozen=True)
class GitHubSource:
    owner: str
    repository: str
    kind: str
    ref: str = ""
    path: str = ""


def get(url, accept="application/vnd.github+json", deadline=None):
    headers = {"User-Agent": "skill4skills/1.0", "Accept": accept}
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if token and urllib.parse.urlparse(url).netloc.lower() == "api.github.com":
        headers["Authorization"] = f"Bearer {token}"

    timeout = TIMEOUT
    if deadline is not None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("static inspection time budget exhausted")
        timeout = min(timeout, max(0.1, remaining))

    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(MAX_BYTES + 1)[:MAX_BYTES]


def parse_github_source(url):
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc.lower()
    parts = [urllib.parse.unquote(part) for part in parsed.path.split("/") if part]

    if host == "raw.githubusercontent.com":
        if len(parts) >= 4 and PurePosixPath(parts[-1]).name == "SKILL.md":
            return GitHubSource(parts[0], parts[1], "blob", parts[2], "/".join(parts[3:]))
        return None

    if host not in {"github.com", "www.github.com"} or len(parts) < 2:
        return None

    repository = parts[1][:-4] if parts[1].endswith(".git") else parts[1]
    if len(parts) == 2:
        return GitHubSource(parts[0], repository, "repository")
    if len(parts) >= 4 and parts[2] == "tree":
        return GitHubSource(parts[0], repository, "tree", parts[3], "/".join(parts[4:]))
    if len(parts) >= 5 and parts[2] == "blob":
        return GitHubSource(parts[0], repository, "blob", parts[3], "/".join(parts[4:]))
    return None


def raw_github_url(source):
    ref = urllib.parse.quote(source.ref, safe="")
    path = urllib.parse.quote(source.path, safe="/")
    return (
        "https://raw.githubusercontent.com/"
        f"{source.owner}/{source.repository}/{ref}/{path}"
    )


def result_envelope(source, results=None, warnings=None, errors=None):
    results = results or []
    return {
        "status": "ok" if results else "error",
        "mode": "remote-inspection",
        "searched_sources": [source],
        "fetched_count": len(results),
        "results": results,
        "warnings": warnings or [],
        "errors": errors or [],
    }


def failure(source, code, message):
    return result_envelope(
        source,
        errors=[{"code": code, "message": message, "source": source}],
    )


def inspect_skill_text(source, text, parent=None):
    item = parse_skill_content(source, text, parent)
    item["security"] = "static inspection only; not installed or executed"
    return item


def inspect_github(source_url, source, deadline):
    repository = f"{source.owner}/{source.repository}"
    if source.kind == "blob":
        if PurePosixPath(source.path).name != "SKILL.md":
            return failure(
                source_url,
                "E_NO_SKILLS",
                "The GitHub blob URL does not point to SKILL.md",
            )
        raw = raw_github_url(source)
        item = inspect_skill_text(
            raw,
            get(raw, "text/plain", deadline).decode("utf-8-sig"),
            PurePosixPath(source.path).parent.name,
        )
        item.update({"repository": repository, "branch": source.ref})
        return result_envelope(source_url, [item])

    api = f"https://api.github.com/repos/{repository}"
    ref = source.ref
    if not ref:
        info = json.loads(get(api, deadline=deadline))
        ref = info["default_branch"]

    tree_url = f"{api}/git/trees/{urllib.parse.quote(ref, safe='')}?recursive=1"
    tree = json.loads(get(tree_url, deadline=deadline))
    prefix = source.path.strip("/")
    paths = []
    for entry in tree.get("tree", []):
        path = entry.get("path", "")
        in_scope = not prefix or path.startswith(f"{prefix}/")
        if (
            entry.get("type") == "blob"
            and PurePosixPath(path).name == "SKILL.md"
            and in_scope
        ):
            paths.append(path)

    warnings = []
    if tree.get("truncated"):
        warnings.append("GitHub returned a truncated repository tree")
    if len(paths) > MAX_RESULTS:
        warnings.append(
            f"Found {len(paths)} SKILL.md files; fetched the first "
            f"{MAX_RESULTS} in source order without ranking"
        )

    results = []
    for path in paths[:MAX_RESULTS]:
        raw_source = GitHubSource(source.owner, source.repository, "blob", ref, path)
        raw = raw_github_url(raw_source)
        try:
            item = inspect_skill_text(
                raw,
                get(raw, "text/plain", deadline).decode("utf-8-sig"),
                PurePosixPath(path).parent.name,
            )
            item.update({"repository": repository, "branch": ref})
            results.append(item)
        except (OSError, UnicodeError, urllib.error.URLError) as error:
            warnings.append(f"{path}: {error}")

    errors = []
    if not results:
        scope = prefix or "repository root"
        errors.append(
            {
                "code": "E_NO_SKILLS",
                "message": f"No SKILL.md files found under {scope}",
                "source": source_url,
            }
        )
    return result_envelope(source_url, results, warnings, errors)


def looks_like_skill_text(text):
    normalized = text.lstrip("\ufeff\r\n ")
    return normalized.startswith("---") and "\nname:" in f"\n{normalized}"


def inspect_static_page(url, deadline):
    text = get(url, "text/html,text/plain", deadline).decode(
        "utf-8-sig", errors="replace"
    )
    path = PurePosixPath(urllib.parse.urlparse(url).path)
    if path.name == "SKILL.md" or looks_like_skill_text(text):
        return result_envelope(
            url,
            [inspect_skill_text(url, text, path.parent.name)],
        )

    parser = Links()
    parser.feed(text)
    targets = []
    for link in parser.items:
        absolute = urllib.parse.urljoin(url, link)
        parsed = urllib.parse.urlparse(absolute)
        is_skill_file = PurePosixPath(parsed.path).name == "SKILL.md"
        if (
            parsed.scheme in {"http", "https"}
            and (is_skill_file or parse_github_source(absolute))
            and absolute not in targets
        ):
            targets.append(absolute)
        if len(targets) >= MAX_LINK_TARGETS:
            break

    if not targets:
        return failure(
            url,
            "E_DISCOVERY_REQUIRED",
            "No directly inspectable Skill links were found; use Agent web discovery",
        )

    responses = [inspect_url(target, deadline) for target in targets]
    return merge_responses([url], responses)


def inspect_url(url, deadline=None):
    deadline = deadline or (time.monotonic() + SOURCE_TIME_BUDGET)
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return failure(url, "E_URL_UNSUPPORTED", "Only HTTP(S) URLs are supported")

    try:
        github_source = parse_github_source(url)
        if github_source:
            return inspect_github(url, github_source, deadline)
        return inspect_static_page(url, deadline)
    except urllib.error.HTTPError as error:
        code = "E_AUTH" if error.code in {401, 403} else "E_NETWORK"
        return failure(url, code, f"HTTP {error.code}: {error.reason}")
    except (
        json.JSONDecodeError,
        OSError,
        TimeoutError,
        UnicodeError,
        ValueError,
        urllib.error.URLError,
    ) as error:
        return failure(url, "E_NETWORK", str(error))


def merge_responses(sources, responses):
    results = []
    seen = set()
    warnings = [
        warning for response in responses for warning in response["warnings"]
    ]
    for response in responses:
        for item in response["results"]:
            key = item.get("source", "").lower()
            if key and key not in seen:
                if len(results) >= MAX_RESULTS:
                    warnings.append(
                        f"More than {MAX_RESULTS} Skill documents were available; "
                        "additional documents were omitted without ranking"
                    )
                    break
                results.append(item)
                seen.add(key)

    return {
        "status": "ok" if results else "error",
        "mode": "remote-inspection",
        "searched_sources": list(sources),
        "fetched_count": len(results),
        "results": results,
        "warnings": list(dict.fromkeys(warnings)),
        "errors": [error for response in responses for error in response["errors"]],
    }


def inspect_urls(urls):
    if len(urls) > MAX_SOURCES:
        return {
            "status": "error",
            "mode": "remote-inspection",
            "searched_sources": list(urls),
            "fetched_count": 0,
            "results": [],
            "warnings": [],
            "errors": [
                {
                    "code": "E_TOO_MANY_SOURCES",
                    "message": f"Provide no more than {MAX_SOURCES} URLs",
                }
            ],
        }

    total_deadline = time.monotonic() + TOTAL_TIME_BUDGET
    responses = []
    for url in urls:
        now = time.monotonic()
        if now >= total_deadline:
            responses.append(
                failure(
                    url,
                    "E_NETWORK",
                    "total static inspection time budget exhausted",
                )
            )
            continue
        deadline = min(total_deadline, now + SOURCE_TIME_BUDGET)
        responses.append(inspect_url(url, deadline))
    return merge_responses(urls, responses)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--url",
        action="append",
        dest="urls",
        metavar="URL",
        required=True,
        help=(
            "Agent-selected concrete remote source; "
            "repeat to provide up to ten URLs."
        ),
    )
    parser.add_argument("--json", action="store_true")
    arguments = parser.parse_args()
    result = inspect_urls(arguments.urls)

    if arguments.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for index, item in enumerate(result["results"], 1):
            print(
                f"{index}. {item['name']} - {item['description']}\n"
                f"   {item['source']}"
            )
        for error in result["errors"]:
            print(f"{error['code']}: {error['message']}", file=sys.stderr)

    return 0 if result["status"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
