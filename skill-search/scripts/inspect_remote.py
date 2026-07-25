#!/usr/bin/env python3
"""Read explicitly selected remote Agent Skill sources without ranking them."""

from __future__ import annotations

import argparse
import html.parser
import http.client
import json
import math
import multiprocessing
import os
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
from dataclasses import dataclass
from pathlib import PurePosixPath

from inspect_local import parse_skill_content


MAX_BYTES = 1_000_000
MAX_SOURCES = 10
MAX_RESULTS = 10
MAX_LINK_TARGETS = 20
MAX_REDIRECTS = 5
MIN_WORKERS = 3
MAX_WORKERS = 5
DEFAULT_WORKERS = 5
SOCKET_TIMEOUT = 5
SOURCE_TIME_BUDGET = 10
PROCESS_STARTUP_GRACE = 2
TOTAL_BUDGET_GRACE = 1
POLL_INTERVAL = 0.02

_network_state = threading.local()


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


def _milliseconds(seconds):
    return round(seconds * 1000, 3)


def _remaining(deadline, stage, url):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError(f"hard deadline exceeded during {stage}: {url}")
    return min(SOCKET_TIMEOUT, max(0.05, remaining))


class _TimedHTTPConnection(http.client.HTTPConnection):
    """HTTP connection with separately measured DNS and TCP phases."""

    def configure(self, deadline, metric, progress):
        self.deadline = deadline
        self.metric = metric
        self.progress = progress

    def _notify(self, stage):
        self.metric["stage"] = stage
        if self.progress:
            self.progress(stage, self.metric["url"])

    def connect(self):
        self._notify("dns")
        started = time.monotonic()
        addresses = socket.getaddrinfo(
            self.host,
            self.port,
            type=socket.SOCK_STREAM,
        )
        self.metric["dns_ms"] += _milliseconds(time.monotonic() - started)

        self._notify("connect")
        started = time.monotonic()
        last_error = None
        for family, socktype, protocol, _, address in addresses:
            candidate = None
            try:
                candidate = socket.socket(family, socktype, protocol)
                candidate.settimeout(
                    _remaining(self.deadline, "connect", self.metric["url"])
                )
                if self.source_address:
                    candidate.bind(self.source_address)
                candidate.connect(address)
                self.sock = candidate
                last_error = None
                break
            except OSError as error:
                last_error = error
                if candidate is not None:
                    candidate.close()

        self.metric["connect_ms"] += _milliseconds(time.monotonic() - started)
        if self.sock is None:
            if last_error is not None:
                raise last_error
            raise OSError(f"Could not connect to {self.host}:{self.port}")


class _TimedHTTPSConnection(_TimedHTTPConnection):
    """HTTPS connection that keeps TCP and TLS timings separate."""

    default_port = 443

    def __init__(self, host, port=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT):
        super().__init__(host, port=port, timeout=timeout)
        self._context = ssl.create_default_context()

    def connect(self):
        super().connect()
        self._notify("tls")
        started = time.monotonic()
        try:
            self.sock.settimeout(
                _remaining(self.deadline, "tls", self.metric["url"])
            )
            self.sock = self._context.wrap_socket(
                self.sock,
                server_hostname=self.host,
            )
        finally:
            self.metric["tls_ms"] += _milliseconds(
                time.monotonic() - started
            )


class PersistentHttpClient:
    """Small direct HTTP(S) pool with timing diagnostics and keep-alive reuse."""

    def __init__(self, progress=None, timing_callback=None):
        self.connections = {}
        self.timings = []
        self.progress = progress
        self.timing_callback = timing_callback

    def close(self):
        for connection in self.connections.values():
            connection.close()
        self.connections.clear()

    def _notify(self, stage, url):
        if self.progress:
            self.progress(stage, url)

    def _record(self, metric):
        metric["total_ms"] = _milliseconds(
            time.monotonic() - metric.pop("_started")
        )
        self.timings.append(metric)
        if self.timing_callback:
            self.timing_callback(dict(metric))

    def _connection(self, parsed, deadline, metric):
        scheme = parsed.scheme.lower()
        host = parsed.hostname
        if not host:
            raise ValueError(f"URL has no host: {metric['url']}")
        port = parsed.port or (443 if scheme == "https" else 80)
        key = (scheme, host.lower(), port)
        connection = self.connections.get(key)
        reused = connection is not None and connection.sock is not None

        if connection is None:
            connection_type = (
                _TimedHTTPSConnection
                if scheme == "https"
                else _TimedHTTPConnection
            )
            connection = connection_type(host, port=port, timeout=SOCKET_TIMEOUT)
            self.connections[key] = connection

        connection.configure(deadline, metric, self.progress)
        metric["connection_reused"] = reused
        if reused:
            connection.sock.settimeout(
                _remaining(deadline, "connection reuse", metric["url"])
            )
        else:
            connection.connect()
        return key, connection

    def _close_connection(self, key):
        connection = self.connections.pop(key, None)
        if connection is not None:
            connection.close()

    def get(self, url, accept, deadline):
        current = url
        for redirect_count in range(MAX_REDIRECTS + 1):
            parsed = urllib.parse.urlparse(current)
            if parsed.scheme not in {"http", "https"}:
                raise ValueError(f"Only HTTP(S) URLs are supported: {current}")

            metric = {
                "url": current,
                "status": None,
                "bytes": 0,
                "dns_ms": 0.0,
                "connect_ms": 0.0,
                "tls_ms": 0.0,
                "first_byte_ms": 0.0,
                "download_ms": 0.0,
                "total_ms": 0.0,
                "connection_reused": False,
                "stage": "start",
                "timed_out": False,
                "_started": time.monotonic(),
            }
            key = None
            recorded = False
            try:
                key, connection = self._connection(parsed, deadline, metric)
                path = urllib.parse.urlunparse(
                    ("", "", parsed.path or "/", parsed.params, parsed.query, "")
                )
                headers = {
                    "User-Agent": "skill4skills/1.0",
                    "Accept": accept,
                    "Accept-Encoding": "identity",
                    "Connection": "keep-alive",
                }
                token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
                if token and parsed.netloc.lower() == "api.github.com":
                    headers["Authorization"] = f"Bearer {token}"

                metric["stage"] = "first_byte"
                self._notify("first_byte", current)
                started = time.monotonic()
                connection.timeout = _remaining(
                    deadline, "first_byte", current
                )
                if connection.sock is not None:
                    connection.sock.settimeout(connection.timeout)
                connection.request("GET", path, headers=headers)
                response = connection.getresponse()
                metric["first_byte_ms"] = _milliseconds(
                    time.monotonic() - started
                )
                metric["status"] = response.status

                metric["stage"] = "download"
                self._notify("download", current)
                started = time.monotonic()
                if connection.sock is not None:
                    connection.sock.settimeout(
                        _remaining(deadline, "download", current)
                    )
                body = response.read(MAX_BYTES + 1)
                metric["download_ms"] = _milliseconds(
                    time.monotonic() - started
                )
                metric["bytes"] = min(len(body), MAX_BYTES)
                metric["stage"] = "complete"

                if len(body) > MAX_BYTES or response.will_close:
                    self._close_connection(key)

                self._record(metric)
                recorded = True

                if response.status in {301, 302, 303, 307, 308}:
                    location = response.getheader("Location")
                    if not location:
                        raise urllib.error.HTTPError(
                            current,
                            response.status,
                            response.reason,
                            response.headers,
                            None,
                        )
                    current = urllib.parse.urljoin(current, location)
                    continue

                if response.status >= 400:
                    raise urllib.error.HTTPError(
                        current,
                        response.status,
                        response.reason,
                        response.headers,
                        None,
                    )
                return body[:MAX_BYTES]
            except (TimeoutError, socket.timeout) as error:
                metric["timed_out"] = True
                metric["error"] = str(error)
                if key is not None:
                    self._close_connection(key)
                if not recorded:
                    self._record(metric)
                raise TimeoutError(
                    f"hard deadline exceeded during {metric['stage']}: {current}"
                ) from error
            except Exception as error:
                metric["error"] = f"{type(error).__name__}: {error}"
                if key is not None:
                    self._close_connection(key)
                if not recorded:
                    self._record(metric)
                raise

        raise ValueError(f"Too many redirects while reading {url}")


def get(url, accept="application/vnd.github+json", deadline=None):
    deadline = deadline or (time.monotonic() + SOURCE_TIME_BUDGET)
    client = getattr(_network_state, "client", None)
    if client is not None:
        return client.get(url, accept, deadline)

    client = PersistentHttpClient()
    try:
        return client.get(url, accept, deadline)
    finally:
        client.close()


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
        "network_timings": [],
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

    # Exact blob/raw SKILL.md URLs take the direct raw-content fast path.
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

    own_client = getattr(_network_state, "client", None) is None
    if own_client:
        _network_state.client = PersistentHttpClient()
    client = _network_state.client
    depth = getattr(_network_state, "depth", 0)
    _network_state.depth = depth + 1
    timing_start = len(client.timings)

    try:
        github_source = parse_github_source(url)
        if github_source:
            response = inspect_github(url, github_source, deadline)
        else:
            response = inspect_static_page(url, deadline)
    except urllib.error.HTTPError as error:
        code = "E_AUTH" if error.code in {401, 403} else "E_NETWORK"
        response = failure(url, code, f"HTTP {error.code}: {error.reason}")
    except (
        json.JSONDecodeError,
        OSError,
        TimeoutError,
        UnicodeError,
        ValueError,
        urllib.error.URLError,
    ) as error:
        response = failure(url, "E_NETWORK", str(error))
    finally:
        _network_state.depth = depth

    if depth == 0:
        response["network_timings"] = client.timings[timing_start:]
    if own_client:
        client.close()
        del _network_state.client
    return response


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
        "network_timings": [
            timing
            for response in responses
            for timing in response.get("network_timings", [])
        ],
    }


def dynamic_total_budget(
    source_count,
    max_workers,
    source_budget=SOURCE_TIME_BUDGET,
    startup_grace=PROCESS_STARTUP_GRACE,
):
    """Return a bounded wall-clock budget for the required concurrency waves."""
    if source_count <= 0:
        return 0
    workers = max(1, min(max_workers, source_count))
    waves = math.ceil(source_count / workers)
    return (
        waves * (source_budget + startup_grace)
        + TOTAL_BUDGET_GRACE
    )


def _safe_send(connection, message):
    try:
        connection.send(message)
    except (BrokenPipeError, EOFError, OSError):
        pass


def _inspect_source_worker(url, source_budget, connection):
    deadline = time.monotonic() + source_budget

    def progress(stage, request_url):
        _safe_send(connection, ("progress", stage, request_url))

    def timing(metric):
        _safe_send(connection, ("timing", metric))

    client = PersistentHttpClient(progress=progress, timing_callback=timing)
    _network_state.client = client
    _network_state.depth = 0
    try:
        response = inspect_url(url, deadline)
    except BaseException as error:  # Preserve one source failure without losing peers.
        response = failure(
            url,
            "E_NETWORK",
            f"inspection worker failed: {type(error).__name__}: {error}",
        )
        response["network_timings"] = list(client.timings)
    finally:
        client.close()

    _safe_send(connection, ("result", response))
    connection.close()


def _timeout_response(url, task, elapsed, source_budget):
    stage = task.get("stage") or "worker startup"
    request_url = task.get("request_url") or url
    response = failure(
        url,
        "E_NETWORK",
        (
            f"hard deadline exceeded during {stage} after "
            f"{source_budget:g}s: {request_url}"
        ),
    )
    partial = list(task.get("timings", []))
    partial.append(
        {
            "url": request_url,
            "status": None,
            "bytes": 0,
            "dns_ms": None,
            "connect_ms": None,
            "tls_ms": None,
            "first_byte_ms": None,
            "download_ms": None,
            "total_ms": _milliseconds(elapsed),
            "connection_reused": None,
            "stage": stage,
            "timed_out": True,
        }
    )
    response["network_timings"] = partial
    return response


def _stop_task(task):
    process = task["process"]
    if process.is_alive():
        process.terminate()
    process.join(timeout=1)
    task["connection"].close()


def inspect_urls(
    urls,
    max_workers=DEFAULT_WORKERS,
    source_budget=SOURCE_TIME_BUDGET,
    startup_grace=PROCESS_STARTUP_GRACE,
):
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
            "network_timings": [],
        }
    if not MIN_WORKERS <= max_workers <= MAX_WORKERS:
        raise ValueError(
            f"max_workers must be between {MIN_WORKERS} and {MAX_WORKERS}"
        )
    if not urls:
        return merge_responses([], [])

    worker_count = min(max_workers, len(urls))
    total_budget = dynamic_total_budget(
        len(urls),
        worker_count,
        source_budget,
        startup_grace,
    )
    total_started = time.monotonic()
    total_deadline = total_started + total_budget
    context = multiprocessing.get_context("spawn")
    pending = list(enumerate(urls))
    active = {}
    responses = [None] * len(urls)

    def start_available():
        while pending and len(active) < worker_count:
            index, url = pending.pop(0)
            parent_connection, child_connection = context.Pipe(duplex=False)
            process = context.Process(
                target=_inspect_source_worker,
                args=(url, source_budget, child_connection),
            )
            process.daemon = True
            process.start()
            child_connection.close()
            active[index] = {
                "process": process,
                "connection": parent_connection,
                "started": time.monotonic(),
                "stage": "worker startup",
                "request_url": url,
                "timings": [],
            }

    start_available()
    while active or pending:
        now = time.monotonic()
        completed = []

        for index, task in list(active.items()):
            connection = task["connection"]
            try:
                while connection.poll():
                    message = connection.recv()
                    kind = message[0]
                    if kind == "progress":
                        task["stage"] = message[1]
                        task["request_url"] = message[2]
                    elif kind == "timing":
                        task["timings"].append(message[1])
                    elif kind == "result":
                        responses[index] = message[1]
                        completed.append(index)
            except (EOFError, OSError):
                pass

            if index in completed:
                continue
            elapsed = now - task["started"]
            if elapsed >= source_budget + startup_grace:
                responses[index] = _timeout_response(
                    urls[index], task, elapsed, source_budget
                )
                completed.append(index)
            elif not task["process"].is_alive():
                responses[index] = failure(
                    urls[index],
                    "E_NETWORK",
                    (
                        "inspection worker exited before returning a result "
                        f"during {task['stage']}: {task['request_url']}"
                    ),
                )
                responses[index]["network_timings"] = list(task["timings"])
                completed.append(index)

        for index in set(completed):
            task = active.pop(index)
            _stop_task(task)

        if time.monotonic() >= total_deadline:
            for index, task in list(active.items()):
                elapsed = time.monotonic() - task["started"]
                responses[index] = _timeout_response(
                    urls[index], task, elapsed, source_budget
                )
                _stop_task(task)
                del active[index]
            for index, url in pending:
                response = failure(
                    url,
                    "E_NETWORK",
                    (
                        f"dynamic total budget of {total_budget:g}s was "
                        "exhausted before this source started"
                    ),
                )
                response["network_timings"] = [
                    {
                        "url": url,
                        "status": None,
                        "bytes": 0,
                        "dns_ms": None,
                        "connect_ms": None,
                        "tls_ms": None,
                        "first_byte_ms": None,
                        "download_ms": None,
                        "total_ms": 0.0,
                        "connection_reused": None,
                        "stage": "not started",
                        "timed_out": True,
                    }
                ]
                responses[index] = response
            pending.clear()
            break

        start_available()
        if active:
            time.sleep(POLL_INTERVAL)

    for index, response in enumerate(responses):
        if response is None:
            responses[index] = failure(
                urls[index],
                "E_NETWORK",
                "inspection ended without a result",
            )

    merged = merge_responses(urls, responses)
    merged["execution"] = {
        "max_workers": worker_count,
        "source_budget_seconds": source_budget,
        "total_budget_seconds": total_budget,
        "elapsed_ms": _milliseconds(time.monotonic() - total_started),
    }
    return merged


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
    parser.add_argument(
        "--workers",
        type=int,
        choices=range(MIN_WORKERS, MAX_WORKERS + 1),
        default=DEFAULT_WORKERS,
        help="Maximum concurrent source inspections (default: 5).",
    )
    parser.add_argument("--json", action="store_true")
    arguments = parser.parse_args()
    result = inspect_urls(arguments.urls, max_workers=arguments.workers)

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
    multiprocessing.freeze_support()
    raise SystemExit(main())
