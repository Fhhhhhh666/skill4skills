# Ranking Rules

Score every candidate on two independent 0–100 scales. Cite direct evidence from its `SKILL.md` or directly listed `scripts/`, `references/`, and `assets/` for every nonzero category. Write `Not documented` when the evidence is absent; do not infer missing capabilities or quality.

## Relevance (0–100)

Relevance measures task fit only and determines ranking.

| Category | Points | Evidence |
|---|---:|---|
| Core capability | 0–40 | Directly performs the requested task |
| Workflow fit | 0–20 | Documented workflow can address the task |
| Input/artifact match | 0–15 | Supports the relevant file, URL, platform, or data |
| Trigger match | 0–10 | Description covers the user's scenario |
| Environment compatibility | 0–10 | Documented requirements fit the current agent, OS, and tools |
| Specification validity | 0–5 | Name, directory, description, and frontmatter are valid |

Treat relevance below 40 as a weak match, not a recommendation.

## Documented quality (0–100)

Documented quality measures how clearly and safely the candidate is specified. It does not measure task fit, security, maintenance activity, repository trust, or actual execution results.

| Category | Points | Evidence |
|---|---:|---|
| Frontmatter and triggers | 0–15 | Clear name; description states purpose, when to use it, and concrete triggers |
| Workflow clarity | 0–20 | Ordered, executable steps with clear inputs and intended outputs |
| Failure modes and recovery | 0–20 | Explicit condition → response or fallback paths for likely failures |
| Boundaries and prohibited actions | 0–15 | Explicit limits, safety constraints, or actions the Skill must not take |
| Actionable inputs and outputs | 0–15 | Specific parameters, formats, paths, commands, or output expectations |
| Resource integration | 0–10 | Referenced scripts, references, and assets exist and have a stated role |
| Runtime neutrality | 0–5 | Instructions are portable or clearly identify runtime-specific requirements |

Award points only for documented evidence. A valid frontmatter alone does not establish workflow clarity, recovery behavior, boundaries, or resource integration.

## Ranking and reporting

The Agent performs rough semantic recall before calling either inspection script. The scripts do not calculate relevance, lexical, or quality scores and do not rank results.

After inspecting the returned content, sort candidates by Relevance, then Documented quality, then Skill name and source path for a stable tie-break. A higher Documented quality score must not move a less relevant candidate ahead of a more relevant one.

Report both scores and their evidence separately. Do not describe Documented quality as a security, trust, maintenance, or performance score.
