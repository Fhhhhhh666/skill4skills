# Ranking Rules

Score each candidate from 0 to 100 and cite `SKILL.md` evidence for every nonzero category.

| Category | Points | Evidence |
|---|---:|---|
| Core capability | 0-40 | Directly performs the requested task |
| Trigger match | 0-20 | Description covers the scenario |
| Input/artifact match | 0-15 | Supports the relevant file, URL, platform, or data |
| Workflow completeness | 0-10 | Provides actionable steps, scripts, or references |
| Environment compatibility | 0-10 | Can run in the current agent, OS, and tools |
| Specification validity | 0-5 | Name, directory, description, and frontmatter are valid |

Use lexical score only for recall and tie-breaking. Break ties by core capability, trigger match, lexical score, then name. Treat scores below 40 as weak matches. Relevance is not a security or quality score.

