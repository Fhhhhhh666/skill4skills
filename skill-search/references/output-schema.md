# Output Schema

## Local

```markdown
## Skill search results
Task: <task>
Source: Local
Paths: <canonical paths>
Inspected: <fetched count>; matches: <count>

| Rank | Skill | Relevance | Documented quality | Purpose | How to use | Path |
|---:|---|---:|---:|---|---|---|

### 1. <skill-name>
- Why it matches: <evidence>
- Documented quality: <score>/100 — <documented evidence>; <Not documented items>
- Usage: <invocation and inputs>
- Limits: <documented limits or unknowns>
- Specification: valid or warnings
```

## Remote

Set `Source` to `Agent discovery + static inspection` when URLs came from the native discovery phase, or `User-provided URL + static inspection` when the user supplied them. Add `Validation` and `Security` columns. End with:

> Remote results received static inspection only. They were not installed or executed. Review licenses, scripts, dependencies, and repository trust before installation.

## Scoring notes

- `Relevance` measures fit for the current task and controls rank.
- `Documented quality` measures only evidence available in `SKILL.md` and directly listed resources; it is not a security, trust, maintenance, or performance score.
- Use `Not documented` for missing evidence. Do not infer capabilities, fallbacks, limits, or resource behavior.

## Errors

`E_USAGE`, `E_PATH_NOT_FOUND`, `E_PATH_DENIED`, `E_NO_SKILLS`, `E_NO_MATCH`, `E_INVALID_SKILL`, `E_TOO_MANY_SOURCES`, `E_NETWORK`, `E_AUTH`, `E_URL_UNSUPPORTED`, and `E_DISCOVERY_REQUIRED`.

## JSON envelope

```json
{"status":"ok","mode":"local-inspection|remote-inspection","searched_sources":[],"fetched_count":0,"results":[{"name":"","description":"","source":"","content":"","valid":true,"warnings":[],"headings":[]}],"warnings":[],"errors":[]}
```

The scripts receive only Agent-selected folders, files, or URLs. `inspect_local.py` retrieves selected local Skill content; `inspect_remote.py` statically retrieves selected remote sources. They return fetched content in input/discovery order without task scoring or ranking. With `--json`, scripts write JSON to stdout and diagnostics to stderr.
