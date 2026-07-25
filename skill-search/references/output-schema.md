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
- Relevance: <score>/100 (<strong|relevant with gaps|weak/partial>) — <category points>; cap: <applied cap or none>
- Why it matches: <direct inspected evidence>
- Documented quality: <score>/100 (<strongly specified|usable with gaps|incomplete|poorly specified>) — <category points>; cap: <applied cap or none>
- Not documented: <missing evidence or none>
- Usage: <invocation and inputs>
- Limits: <documented limits or unknowns>
- Specification: valid or warnings
```

## Remote

Set `Source` to `Source-specific search + static inspection` when candidates came from dedicated source scripts, `Native web fallback + static inspection` when last-resort native discovery was required, or `User-provided URL + static inspection` when the user supplied them. For mixed discovery, list each applicable label. Add `Validation` and `Security` columns. State which source scripts were attempted, how many unique records each contributed, and whether native fallback was used. End with:

> Remote results received static inspection only. They were not installed or executed. Review licenses, scripts, dependencies, and repository trust before installation.

## Scoring notes

- `Relevance` measures fit for the current task and controls rank.
- `Documented quality` measures only evidence available in `SKILL.md` and directly listed resources; it is not a security, trust, maintenance, or performance score.
- Never display the Discovery shortlist score as a final score.
- Show category points and every cap that changes a raw total.
- Use `Not documented` for missing evidence. Do not infer capabilities, fallbacks, limits, or resource behavior.

## Errors

`E_USAGE`, `E_PATH_NOT_FOUND`, `E_PATH_DENIED`, `E_NO_SKILLS`, `E_NO_MATCH`, `E_INVALID_SKILL`, `E_TOO_MANY_SOURCES`, `E_NETWORK`, `E_AUTH`, `E_URL_UNSUPPORTED`, and `E_DISCOVERY_REQUIRED`.

## JSON envelope

```json
{"status":"ok","mode":"local-inspection|remote-inspection","searched_sources":[],"fetched_count":0,"results":[{"name":"","description":"","source":"","content":"","valid":true,"warnings":[],"headings":[]}],"warnings":[],"errors":[]}
```

The scripts receive only Agent-selected folders, files, or URLs. `inspect_local.py` retrieves selected local Skill content; `inspect_remote.py` statically retrieves selected remote sources. They return fetched content in input/discovery order without task scoring or ranking. With `--json`, scripts write JSON to stdout and diagnostics to stderr.
