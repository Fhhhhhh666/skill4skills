# Skill Help Response Template and SOP

Use this reference after `scripts/inspect_skill.py --json` returns. Write the
user-facing response in the user's language. Keep the headings below in English
unless translating them improves clarity for that user.

## Contents

- [Operating Procedure](#operating-procedure)
- [Evidence Rules](#evidence-rules)
- [Successful Lookup Template](#successful-lookup-template)
- [Natural-Language Outcome Templates](#natural-language-outcome-templates)
- [Completion Checklist](#completion-checklist)

## Operating Procedure

1. Read the user's question and the script result.
2. Convert the result status into a natural-language outcome. Never expose an
   internal error code to the user.
3. Answer the user's question in the first one to three sentences.
4. Separate documented facts from inferences. Treat only the script output, the
   target `SKILL.md`, and the resources listed by the script as evidence.
5. Assess the Skill's relevance to the author's current task. If the task is
   unavailable or the evidence does not establish a connection, say so.
6. Describe practical help only when it follows from the documented evidence.
   State any prerequisite or limitation next to the proposed help.
7. End with the source and validation status.

Use an adaptive level of detail: always include **Direct answer**, **Task
relevance**, **Limits and next step**, and **Source**. Expand **Skill
assessment** and **How it can help** when the user asks for documentation,
instructions, or a detailed comparison.

## Evidence Rules

- Label statements drawn from the script output or `SKILL.md` as documented.
- Label conclusions about usefulness or task fit as inference.
- Write `Not documented` when a requested fact is absent.
- Do not infer commands, dependencies, compatibility, permissions, or behavior
  from a directory name, a file name, or an undocumented assumption.
- Do not invent the author's task context. Use `No demonstrated relevance` if
  the current task is unknown or the connection is unsupported.
- Do not automatically choose among duplicate matches or suggested names.

## Successful Lookup Template

Use the following structure for a single valid match. Omit optional bullets
only when they do not help answer the question.

```markdown
## Direct answer

[Answer the user's question in 1-3 sentences. State the documented conclusion
first.]

## Skill assessment

- **Purpose (documented):** [description]
- **When to use (documented):** [triggers or `Not documented`]
- **Inputs (documented):** [parameters, files, paths, or `Not documented`]
- **Usage (documented):** [documented invocation or natural-language trigger]
- **Workflow (documented):** [brief ordered summary or `Not documented`]
- **Resources (documented):** [scripts, references, and assets returned by the
  inspector; say `None listed` for an empty category]
- **Environment and dependencies (documented):** [requirements or
  `Not documented`]

## Task relevance

- **Assessment:** [Directly relevant | Potentially relevant | No demonstrated
  relevance]
- **Evidence:** [documented fact that supports the assessment, or `Not
  documented`]
- **Inference:** [clearly labeled reasoning about the author's current task, or
  `No task context was provided`]

## How it can help

1. [Concrete, evidence-based way the Skill can help.] **Prerequisite:**
   [required input, environment, or `None documented`].
2. [Optional second help case.] **Limit:** [known limit or `Not documented`].
3. [Optional third help case.]

## Limits and next step

- **Limits and safety:** [documented restrictions, warnings, or `Not documented`]
- **Next step:** [the smallest useful action the user can take now]

## Source

- **Skill:** [exact skill name]
- **Definition:** [absolute path to SKILL.md]
- **Validation:** [valid | valid with warnings]
- **Warnings:** [warnings, or `None`]
```

## Natural-Language Outcome Templates

Use these instead of exposing internal status or error codes.

### Missing Skill Name

```markdown
I need the exact name of the Skill you want to inspect. For example:

`-n [skill-name]`

or: `How do I use [skill-name]?`
```

### Skill Not Found

```markdown
I could not find a Skill named `[requested name]` in these locations:

- [searched source]

[If suggestions exist:]
The closest names I found are: [up to five suggestions].

Please provide the exact name or a Skill directory to inspect. I will not choose
a suggested Skill automatically.
```

### Multiple Exact Matches

```markdown
I found multiple Skills named `[requested name]`, so I cannot determine which one
you mean:

- [absolute SKILL.md path]
- [absolute SKILL.md path]

Please choose one path to inspect.
```

### Invalid, Unsafe, or Unreadable Skill

```markdown
I found the requested Skill, but I could not safely complete its inspection.

- **Issue:** [plain-language explanation]
- **Affected path:** [path]
- **Next step:** [repair the metadata, choose another path, or grant access as
  appropriate]
```

Do not include internal error identifiers in any of these responses.

## Completion Checklist

Before responding, verify all applicable items:

- The first paragraph answers the user's question.
- Every factual statement has documented support.
- Every conclusion about task fit is labeled as inference.
- Missing information says `Not documented`.
- Resource files are reported from the inspector output, not guessed.
- Duplicate and not-found outcomes ask for clarification without selecting a
  candidate.
- No internal error code appears in the user-facing response.
- The source names the exact Skill, absolute definition path, and validation
  status.
