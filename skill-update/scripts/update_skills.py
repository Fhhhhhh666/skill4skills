#!/usr/bin/env python3
"""Safely fast-forward Git repositories containing Agent Skills."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


SKIP_DIRECTORIES = {
    ".git",
    ".hg",
    ".svn",
    ".tox",
    ".venv",
    "__pycache__",
    "node_modules",
    "venv",
}


def sanitize_message(message: str) -> str:
    return re.sub(
        r"(?i)(https?://)[^/@\s]+@",
        r"\1***@",
        message,
    )


def run_git(
    repository: Path,
    arguments: Sequence[str],
    timeout: int,
    config: Optional[Sequence[str]] = None,
) -> subprocess.CompletedProcess:
    command = [
        "git",
        "-c",
        "core.fsmonitor=false",
        "-c",
        "submodule.recurse=false",
    ]
    for item in config or ():
        command.extend(["-c", item])
    command.extend(["-C", str(repository)])
    command.extend(arguments)
    environment = os.environ.copy()
    environment["GIT_TERMINAL_PROMPT"] = "0"
    return subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        env=environment,
    )


def git_text(
    repository: Path,
    arguments: Sequence[str],
    timeout: int,
) -> Tuple[Optional[str], Optional[str]]:
    try:
        completed = run_git(repository, arguments, timeout)
    except subprocess.TimeoutExpired:
        return None, "Git command timed out."
    except OSError as error:
        return None, "Git could not be started: {0}".format(error)
    if completed.returncode:
        detail = completed.stderr.strip() or completed.stdout.strip()
        return None, sanitize_message(detail) if detail else "Git command failed."
    return completed.stdout.strip(), None


def discover_skill_files(paths: Iterable[Path]) -> Tuple[List[Path], List[str]]:
    discovered = {}
    invalid_paths = []

    for supplied in paths:
        try:
            resolved = supplied.expanduser().resolve(strict=True)
        except (OSError, RuntimeError) as error:
            invalid_paths.append("{0}: {1}".format(supplied, error))
            continue

        if resolved.is_file():
            if resolved.name == "SKILL.md":
                discovered[os.path.normcase(str(resolved))] = resolved
            else:
                invalid_paths.append(
                    "{0}: the file is not named SKILL.md".format(resolved)
                )
            continue

        if not resolved.is_dir():
            invalid_paths.append("{0}: not a directory".format(resolved))
            continue

        pending = [resolved]
        visited_directories = set()
        while pending:
            directory = pending.pop()
            try:
                canonical_directory = directory.resolve(strict=True)
            except (OSError, RuntimeError) as error:
                invalid_paths.append("{0}: {1}".format(directory, error))
                continue
            directory_key = os.path.normcase(str(canonical_directory))
            if directory_key in visited_directories:
                continue
            visited_directories.add(directory_key)

            skill_file = canonical_directory / "SKILL.md"
            if skill_file.is_file():
                canonical_skill = skill_file.resolve()
                discovered[os.path.normcase(str(canonical_skill))] = canonical_skill

            try:
                children = list(canonical_directory.iterdir())
            except OSError as error:
                invalid_paths.append(
                    "{0}: could not read directory: {1}".format(
                        canonical_directory, error
                    )
                )
                continue
            for child in children:
                if child.name in SKIP_DIRECTORIES:
                    continue
                try:
                    if child.is_dir():
                        pending.append(child)
                except OSError as error:
                    invalid_paths.append("{0}: {1}".format(child, error))

    return sorted(discovered.values(), key=lambda path: str(path).lower()), invalid_paths


def enclosing_repository(skill_file: Path, timeout: int) -> Optional[Path]:
    output, error = git_text(
        skill_file.parent, ["rev-parse", "--show-toplevel"], timeout
    )
    if error or not output:
        return None
    return Path(output).resolve()


def repository_map(
    skill_files: Iterable[Path], timeout: int
) -> Tuple[Dict[Path, List[Path]], List[Path]]:
    repositories = {}
    non_git_skills = []
    for skill_file in skill_files:
        repository = enclosing_repository(skill_file, timeout)
        if repository is None:
            non_git_skills.append(skill_file)
            continue
        repositories.setdefault(repository, []).append(skill_file)
    return repositories, non_git_skills


def result_record(
    repository: Path,
    skills: Sequence[Path],
    status: str,
    message: str,
    branch: Optional[str] = None,
    upstream: Optional[str] = None,
    before: Optional[str] = None,
    after: Optional[str] = None,
) -> Dict[str, object]:
    return {
        "repository": str(repository),
        "skills": [str(path) for path in skills],
        "status": status,
        "message": message,
        "branch": branch,
        "upstream": upstream,
        "before": before,
        "after": after,
    }


def update_repository(
    repository: Path, skills: Sequence[Path], timeout: int
) -> Dict[str, object]:
    before, error = git_text(repository, ["rev-parse", "HEAD"], timeout)
    if error:
        return result_record(repository, skills, "failed", error)

    dirty, error = git_text(
        repository,
        ["status", "--porcelain", "--untracked-files=normal"],
        timeout,
    )
    if error:
        return result_record(
            repository, skills, "failed", error, before=before, after=before
        )
    if dirty:
        return result_record(
            repository,
            skills,
            "skipped",
            "Working tree has staged, tracked, or untracked changes.",
            before=before,
            after=before,
        )

    branch, error = git_text(
        repository, ["symbolic-ref", "--quiet", "--short", "HEAD"], timeout
    )
    if error or not branch:
        return result_record(
            repository,
            skills,
            "skipped",
            "HEAD is detached.",
            before=before,
            after=before,
        )

    upstream, error = git_text(
        repository,
        ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"],
        timeout,
    )
    if error or not upstream:
        return result_record(
            repository,
            skills,
            "skipped",
            "The current branch has no configured upstream.",
            branch=branch,
            before=before,
            after=before,
        )

    remote, error = git_text(
        repository, ["config", "--get", "branch.{0}.remote".format(branch)], timeout
    )
    if error or not remote or remote == ".":
        return result_record(
            repository,
            skills,
            "skipped",
            "The upstream is not backed by a fetchable remote.",
            branch=branch,
            upstream=upstream,
            before=before,
            after=before,
        )

    try:
        fetched = run_git(
            repository,
            ["fetch", "--prune", remote],
            timeout,
            config=["fetch.recurseSubmodules=false"],
        )
    except subprocess.TimeoutExpired:
        return result_record(
            repository,
            skills,
            "failed",
            "Fetching the upstream remote timed out.",
            branch=branch,
            upstream=upstream,
            before=before,
            after=before,
        )
    except OSError as error:
        return result_record(
            repository,
            skills,
            "failed",
            "Git could not be started: {0}".format(error),
            branch=branch,
            upstream=upstream,
            before=before,
            after=before,
        )
    if fetched.returncode:
        detail = fetched.stderr.strip() or fetched.stdout.strip()
        return result_record(
            repository,
            skills,
            "failed",
            sanitize_message(detail) if detail else "Fetching the upstream remote failed.",
            branch=branch,
            upstream=upstream,
            before=before,
            after=before,
        )

    counts, error = git_text(
        repository,
        ["rev-list", "--left-right", "--count", "HEAD...@{upstream}"],
        timeout,
    )
    if error or not counts:
        return result_record(
            repository,
            skills,
            "failed",
            error or "Could not compare the local and upstream branches.",
            branch=branch,
            upstream=upstream,
            before=before,
            after=before,
        )
    try:
        ahead_text, behind_text = counts.split()
        ahead = int(ahead_text)
        behind = int(behind_text)
    except (ValueError, TypeError):
        return result_record(
            repository,
            skills,
            "failed",
            "Git returned an invalid ahead/behind comparison.",
            branch=branch,
            upstream=upstream,
            before=before,
            after=before,
        )

    if ahead and behind:
        return result_record(
            repository,
            skills,
            "skipped",
            "Local and upstream histories have diverged.",
            branch=branch,
            upstream=upstream,
            before=before,
            after=before,
        )
    if ahead:
        return result_record(
            repository,
            skills,
            "skipped",
            "The local branch is ahead of its upstream; no remote update is needed.",
            branch=branch,
            upstream=upstream,
            before=before,
            after=before,
        )
    if not behind:
        return result_record(
            repository,
            skills,
            "up-to-date",
            "Already at the latest upstream revision.",
            branch=branch,
            upstream=upstream,
            before=before,
            after=before,
        )

    with tempfile.TemporaryDirectory(prefix="skill-update-hooks-") as hooks_path:
        try:
            merged = run_git(
                repository,
                ["merge", "--ff-only", "@{upstream}"],
                timeout,
                config=[
                    "core.hooksPath={0}".format(hooks_path),
                    "submodule.recurse=false",
                ],
            )
        except subprocess.TimeoutExpired:
            return result_record(
                repository,
                skills,
                "failed",
                "The fast-forward update timed out.",
                branch=branch,
                upstream=upstream,
                before=before,
                after=before,
            )
        except OSError as error:
            return result_record(
                repository,
                skills,
                "failed",
                "Git could not be started: {0}".format(error),
                branch=branch,
                upstream=upstream,
                before=before,
                after=before,
            )
    if merged.returncode:
        detail = merged.stderr.strip() or merged.stdout.strip()
        return result_record(
            repository,
            skills,
            "failed",
            sanitize_message(detail) if detail else "The repository could not be fast-forwarded.",
            branch=branch,
            upstream=upstream,
            before=before,
            after=before,
        )

    after, error = git_text(repository, ["rev-parse", "HEAD"], timeout)
    if error:
        return result_record(
            repository,
            skills,
            "failed",
            "The update completed, but the new commit could not be read: {0}".format(
                error
            ),
            branch=branch,
            upstream=upstream,
            before=before,
        )
    return result_record(
        repository,
        skills,
        "updated",
        "Fast-forwarded to the latest upstream revision.",
        branch=branch,
        upstream=upstream,
        before=before,
        after=after,
    )


def update_skills(paths: Sequence[Path], timeout: int = 60) -> Dict[str, object]:
    skill_files, invalid_paths = discover_skill_files(paths)
    repositories, non_git_skills = repository_map(skill_files, timeout)
    repository_results = [
        update_repository(repository, repositories[repository], timeout)
        for repository in sorted(repositories, key=lambda path: str(path).lower())
    ]

    counts = {
        status: sum(
            1 for item in repository_results if item["status"] == status
        )
        for status in ("updated", "up-to-date", "skipped", "failed")
    }
    partial = bool(invalid_paths or non_git_skills or counts["skipped"] or counts["failed"])
    return {
        "status": "partial" if partial else "ok",
        "paths": [str(path) for path in paths],
        "skills_found": len(skill_files),
        "repositories_found": len(repositories),
        "counts": counts,
        "invalid_paths": invalid_paths,
        "non_git_skills": [str(path) for path in non_git_skills],
        "repositories": repository_results,
    }


def print_human(result: Dict[str, object]) -> None:
    print(
        "Found {0} Skill file(s) in {1} Git repository/repositories.".format(
            result["skills_found"], result["repositories_found"]
        )
    )
    counts = result["counts"]
    print(
        "Updated: {0}; current: {1}; skipped: {2}; failed: {3}.".format(
            counts["updated"],
            counts["up-to-date"],
            counts["skipped"],
            counts["failed"],
        )
    )
    for item in result["repositories"]:
        print("[{0}] {1}: {2}".format(
            item["status"], item["repository"], item["message"]
        ))
    for path in result["non_git_skills"]:
        print("[skipped] {0}: not backed by Git.".format(path))
    for message in result["invalid_paths"]:
        print("[invalid] {0}".format(message))


def parse_arguments(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Safely update Git repositories containing Agent Skills."
    )
    parser.add_argument(
        "-path",
        "--path",
        action="append",
        required=True,
        dest="paths",
        metavar="PATH",
        help="Skill directory or exact SKILL.md path; repeat for multiple roots.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=60,
        help="Maximum seconds for each Git command (default: 60).",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    arguments = parser.parse_args(argv)
    if arguments.timeout < 1:
        parser.error("--timeout must be at least 1")
    return arguments


def main(argv: Optional[Sequence[str]] = None) -> int:
    arguments = parse_arguments(argv)
    result = update_skills(
        [Path(path) for path in arguments.paths],
        timeout=arguments.timeout,
    )
    if arguments.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_human(result)
    return 1 if result["counts"]["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
