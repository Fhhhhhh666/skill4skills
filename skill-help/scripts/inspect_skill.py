#!/usr/bin/env python3
"""Locate and summarize a named local Agent Skill without executing it."""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
from pathlib import Path


SKIP = {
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


def default_roots():
    roots = [
        Path(path)
        for path in os.getenv("SKILL_PATHS", "").split(os.pathsep)
        if path
    ]
    if os.getenv("CODEX_HOME"):
        roots.append(Path(os.environ["CODEX_HOME"]) / "skills")

    home = Path.home()
    roots += [
        home / ".codex" / "skills",
        home / ".claude" / "skills",
        home / ".agents" / "skills",
    ]
    return roots


def resolve_roots(values):
    items = (
        [Path(os.path.expandvars(value)).expanduser() for value in values]
        if values
        else default_roots()
    )
    roots = []
    seen = set()

    for item in items:
        try:
            resolved = item.resolve(strict=True)
        except OSError:
            continue

        key = os.path.normcase(str(resolved))
        if resolved.is_dir() and key not in seen:
            roots.append(resolved)
            seen.add(key)

    return roots


def find_files(roots, max_depth=3):
    found = {}
    visited = set()

    def walk(directory, depth):
        if depth > max_depth:
            return

        try:
            key = os.path.normcase(str(directory.resolve()))
            if key in visited:
                return
            visited.add(key)
            entries = list(directory.iterdir())
        except OSError:
            return

        skill_file = directory / "SKILL.md"
        if skill_file.is_file():
            found[os.path.normcase(str(skill_file.resolve()))] = skill_file
            return

        for entry in entries:
            try:
                if entry.name not in SKIP and entry.is_dir():
                    walk(entry, depth + 1)
            except OSError:
                pass

    for root in roots:
        walk(root, 0)

    return sorted(found.values(), key=lambda path: str(path).lower())


def sections(body):
    matches = list(re.finditer(r"^(#{1,3})\s+(.+?)\s*$", body, re.M))
    result = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        result[match.group(2).strip()] = body[match.end() : end].strip()
    return result


def resources(root):
    real_root = root.resolve()
    result = {}
    errors = []

    for folder_name in ("scripts", "references", "assets"):
        folder = root / folder_name
        items = []
        if folder.is_dir():
            for child in sorted(folder.rglob("*")):
                if not child.is_file():
                    continue
                if any(part in SKIP for part in child.relative_to(root).parts):
                    continue
                try:
                    child.resolve().relative_to(real_root)
                except (OSError, ValueError):
                    errors.append(
                        {"code": "E_REFERENCE_ESCAPE", "message": str(child)}
                    )
                    continue
                items.append(child.relative_to(root).as_posix())
        result[folder_name] = items

    return result, errors


def inspect(name, path_values):
    roots = resolve_roots(path_values)
    records = []
    warnings = []

    for skill_file in find_files(roots):
        try:
            metadata, body = parse_frontmatter(
                skill_file.read_text(encoding="utf-8-sig")
            )
            records.append((skill_file, metadata, body))
        except (OSError, UnicodeError) as error:
            warnings.append(f"{skill_file}: {error}")

    matches = [record for record in records if record[1].get("name") == name]
    searched_sources = [str(root) for root in roots]
    if len(matches) > 1:
        return {
            "status": "error",
            "name": name,
            "searched_sources": searched_sources,
            "results": [],
            "warnings": warnings,
            "errors": [
                {
                    "code": "E_AMBIGUOUS_NAME",
                    "message": "Multiple exact matches",
                    "paths": [str(match[0].resolve()) for match in matches],
                }
            ],
        }

    if not matches:
        names = sorted(
            {record[1].get("name", "") for record in records if record[1].get("name")}
        )
        suggestions = difflib.get_close_matches(name, names, n=5, cutoff=0.6)
        return {
            "status": "error",
            "name": name,
            "searched_sources": searched_sources,
            "results": [],
            "suggestions": suggestions,
            "warnings": warnings,
            "errors": [{"code": "E_SKILL_NOT_FOUND", "message": name}],
        }

    skill_file, metadata, body = matches[0]
    validation = []
    if not NAME_RE.fullmatch(name):
        validation.append("invalid name")
    if skill_file.parent.name != name:
        validation.append("name does not match parent directory")
    if not metadata.get("description"):
        validation.append("missing description")

    resource_map, resource_errors = resources(skill_file.parent)
    result = {
        "status": "ok",
        "name": name,
        "description": metadata.get("description", ""),
        "path": str(skill_file.resolve()),
        "valid": not validation,
        "validation_warnings": validation,
        "sections": sections(body),
        "headings": re.findall(r"^#{1,3}\s+(.+)$", body, re.M),
        "searched_sources": searched_sources,
        "warnings": warnings,
        "errors": resource_errors,
        "resources": resource_map,
    }
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-n", "--name", required=True)
    parser.add_argument("-path", "--path", action="append", dest="paths")
    parser.add_argument("--json", action="store_true")
    arguments = parser.parse_args()

    result = inspect(arguments.name, arguments.paths)
    if arguments.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["status"] == "ok":
        print(
            f"Skill: {result['name']}\n"
            f"Purpose: {result['description']}\n"
            f"Path: {result['path']}"
        )
        for heading, content in result["sections"].items():
            print(f"\n## {heading}\n{content}")
        print("\n## Resources")
        for folder_name, files in result["resources"].items():
            print(f"{folder_name}:")
            for file_name in files:
                print(f"- {file_name}")
    else:
        for error in result["errors"]:
            print(f"{error['code']}: {error['message']}", file=sys.stderr)
        for suggestion in result.get("suggestions", []):
            print(f"Suggestion: {suggestion}")

    return 0 if result["status"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
