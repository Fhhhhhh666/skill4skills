---
name: skill-help
description: Locate a named local Agent Skill and explain its purpose, triggers, inputs, workflow, resources, examples, limitations, and usage without executing it. Use when the user requests help, documentation, instructions, or usage details for a specific skill, especially with -n or phrases such as "如何使用某个 skill".
---

# Skill Help

Explain one named local Agent Skill. Inspect only; never execute the target skill.

## Workflow

1. Require an exact skill name through `-n` or an unambiguous natural-language equivalent. Return `E_USAGE` when absent.
2. Resolve roots in order: explicit `-path`, `SKILL_PATHS`, `$CODEX_HOME/skills`, `~/.codex/skills`, `~/.claude/skills`, `~/.agents/skills`.
3. Run `scripts/inspect_skill.py -n NAME --json`; pass each explicit root with `-path`.
4. Match frontmatter `name`, not merely the directory name.
5. Return `E_AMBIGUOUS_NAME` for multiple exact matches and require a path choice.
6. Show up to five name suggestions for no exact match; never select one automatically.
7. Explain description, triggers, inputs, workflow, resources, examples, requirements, limits, and source with [the output schema](references/output-schema.md).
8. Say `Not documented` for absent information. Never invent commands, parameters, dependencies, or capabilities.

## Boundaries

- Read the complete `SKILL.md` and list direct files under `scripts/`, `references/`, and `assets/` when helpful.
- Read a directly referenced file only when necessary; reject paths outside the skill root and do not recursively follow references.
- Never run scripts to infer behavior.
- Report documentation/script inconsistencies and require verification before execution.

## Examples

Correct: `skill-help -n pdf-processing` explains the exact local skill and cites its path.

Correct: two exact matches produce `E_AMBIGUOUS_NAME` rather than silently preferring Codex or Claude.

Incorrect: run `scripts/install.py --help` merely to explain the skill.

Incorrect: infer Windows compatibility when the skill documents only Bash.

