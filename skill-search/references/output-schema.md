# Output Schema

## Local

```markdown
## Skill search results
Task: <task>
Source: Local
Paths: <canonical paths>
Discovered: <valid count>; matches: <count>

| Rank | Skill | Relevance | Purpose | How to use | Path |
|---:|---|---:|---|---|---|

### 1. <skill-name>
- Why it matches: <evidence>
- Usage: <invocation and inputs>
- Limits: <documented limits or unknowns>
- Specification: valid or warnings
```

## Remote

Add `Source`, `Validation`, and `Security` columns. End with:

> Remote results received static inspection only. They were not installed or executed. Review licenses, scripts, dependencies, and repository trust before installation.

## Errors

`E_USAGE`, `E_PATH_NOT_FOUND`, `E_PATH_DENIED`, `E_NO_SKILLS`, `E_NO_MATCH`, `E_INVALID_SKILL`, `E_NETWORK`, `E_AUTH`, and `E_URL_UNSUPPORTED`.

## JSON envelope

```json
{"status":"ok","query":"task","mode":"local","searched_sources":[],"results":[],"warnings":[],"errors":[]}
```

With `--json`, scripts write JSON to stdout and diagnostics to stderr.

