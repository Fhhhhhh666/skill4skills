#!/usr/bin/env python3
"""Recursively inspect selected local folders without scoring or ranking Skills."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path


MAX_SOURCES = 10
MAX_RESULTS = 10
MAX_DEPTH = 3
SKIP_DIRECTORIES = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
}
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def parse_frontmatter(text):
    text = text.replace("\r\n", "\n")
    match = re.match(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", text, re.S)
    if not match:
        return {}, text

    data = {}
    lines = match.group(1).splitlines()
    index = 0
    while index < len(lines):
        field = re.match(r"^([\w-]+):\s*(.*)$", lines[index])
        if not field:
            index += 1
            continue

        key, value = field.group(1), field.group(2).strip()
        if value in {">", "|", ">-", "|-"}:
            parts = []
            index += 1
            while index < len(lines) and (
                not lines[index].strip() or lines[index][:1].isspace()
            ):
                parts.append(lines[index].strip())
                index += 1
            data[key] = " ".join(filter(None, parts))
            continue

        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        data[key] = value
        index += 1

    return data, text[match.end() :]


def validate(path, metadata):
    warnings = []
    name = metadata.get("name", "")
    description = metadata.get("description", "")

    if not name:
        warnings.append("missing name")
    elif not NAME_RE.fullmatch(name):
        warnings.append("invalid name")
    elif name != path.parent.name:
        warnings.append("name does not match parent directory")

    if not description:
        warnings.append("missing description")
    elif len(description) > 1024:
        warnings.append("description exceeds 1024 characters")

    return warnings


def parse_skill_content(source, text, parent=None):
    """Return documented Skill content without assigning a score or rank."""
    metadata, body = parse_frontmatter(text)
    name = metadata.get("name", parent or "")
    description = metadata.get("description", "")
    validation_path = (
        Path(source) if parent is None else Path(parent) / "SKILL.md"
    )
    warnings = validate(validation_path, metadata)
    return {
        "name": name,
        "description": description,
        "source": source,
        "content": text,
        "valid": not warnings,
        "warnings": warnings,
        "headings": re.findall(r"^#{1,3}\s+(.+)$", body, re.M)[:12],
    }


def resolve_source(value):
    """Resolve a candidate folder or direct SKILL.md path."""
    requested = Path(os.path.expandvars(value)).expanduser()
    try:
        resolved = requested.resolve(strict=True)
    except FileNotFoundError:
        return None, {
            "code": "E_PATH_NOT_FOUND",
            "message": str(requested),
            "source": value,
        }
    except OSError as error:
        return None, {
            "code": "E_PATH_DENIED",
            "message": f"{requested}: {error}",
            "source": value,
        }

    if resolved.is_file() and resolved.name != "SKILL.md":
        return None, {
            "code": "E_INVALID_SKILL",
            "message": (
                "Expected a candidate folder or a direct file named SKILL.md"
            ),
            "source": str(resolved),
        }
    if not resolved.is_dir() and not resolved.is_file():
        return None, {
            "code": "E_INVALID_SKILL",
            "message": "Expected a directory or a direct SKILL.md file",
            "source": str(resolved),
        }
    return resolved, None


def find_skill_files(source, max_depth=MAX_DEPTH):
    """Find SKILL.md files at depths 0 through max_depth in source order."""
    if source.is_file():
        return [source], []

    found = []
    warnings = []
    visited = set()

    def walk(directory, depth):
        try:
            key = os.path.normcase(str(directory.resolve()))
            if key in visited:
                return
            visited.add(key)
        except OSError as error:
            warnings.append(f"{directory}: {error}")
            return

        skill_file = directory / "SKILL.md"
        if skill_file.is_file():
            found.append(skill_file)
            return
        if depth >= max_depth:
            return

        try:
            entries = directory.iterdir()
            for entry in entries:
                try:
                    if (
                        entry.name not in SKIP_DIRECTORIES
                        and entry.is_dir()
                    ):
                        walk(entry, depth + 1)
                except OSError as error:
                    warnings.append(f"{entry}: {error}")
        except OSError as error:
            warnings.append(f"{directory}: {error}")

    walk(source, 0)
    return found, warnings


def inspect_local_sources(values):
    if len(values) > MAX_SOURCES:
        return {
            "status": "error",
            "mode": "local-inspection",
            "searched_sources": list(values),
            "fetched_count": 0,
            "results": [],
            "warnings": [],
            "errors": [
                {
                    "code": "E_TOO_MANY_SOURCES",
                    "message": f"Provide no more than {MAX_SOURCES} Skill folders",
                }
            ],
        }

    results = []
    warnings = []
    errors = []
    searched_sources = []
    seen_sources = set()
    seen_files = set()

    for value in values:
        source, error = resolve_source(value)
        if error:
            errors.append(error)
            continue

        source_key = os.path.normcase(str(source))
        if source_key in seen_sources:
            continue
        seen_sources.add(source_key)
        searched_sources.append(str(source))

        skill_files, traversal_warnings = find_skill_files(source)
        warnings.extend(traversal_warnings)
        if not skill_files:
            errors.append(
                {
                    "code": "E_NO_SKILLS",
                    "message": (
                        f"No SKILL.md file found within {MAX_DEPTH} levels"
                    ),
                    "source": str(source),
                }
            )
            continue

        for skill_file in skill_files:
            file_key = os.path.normcase(str(skill_file.resolve()))
            if file_key in seen_files:
                continue
            if len(results) >= MAX_RESULTS:
                warnings.append(
                    f"More than {MAX_RESULTS} Skill documents were available; "
                    "additional documents were omitted without ranking"
                )
                break
            seen_files.add(file_key)
            try:
                text = skill_file.read_text(encoding="utf-8-sig")
                results.append(parse_skill_content(str(skill_file), text))
            except (OSError, UnicodeError) as read_error:
                errors.append(
                    {
                        "code": "E_PATH_DENIED",
                        "message": str(read_error),
                        "source": str(skill_file),
                    }
                )

    if not results and not errors:
        errors.append(
            {
                "code": "E_NO_SKILLS",
                "message": "No readable SKILL.md files were provided",
            }
        )

    return {
        "status": "ok" if results else "error",
        "mode": "local-inspection",
        "searched_sources": searched_sources,
        "fetched_count": len(results),
        "results": results,
        "warnings": warnings,
        "errors": errors,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skill",
        action="append",
        dest="skills",
        metavar="PATH",
        required=True,
        help=(
            "Agent-selected Skill folder or direct SKILL.md path; "
            "repeat to provide up to ten sources. Folders are searched "
            "recursively to a maximum depth of three."
        ),
    )
    parser.add_argument("--json", action="store_true")
    arguments = parser.parse_args()
    result = inspect_local_sources(arguments.skills)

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
