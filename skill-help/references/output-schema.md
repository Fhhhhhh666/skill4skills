# Skill Help Response Template and SOP

Use this reference after `scripts/inspect_skill.py --json` returns. Write the
user-facing response in the user's language. Use the English or Chinese success
template below to match the user; translate the same structure for other
languages.

## Contents

- [Operating Procedure](#operating-procedure)
- [Evidence Rules](#evidence-rules)
- [Successful Lookup Template](#successful-lookup-template)
- [中文成功查询模板](#中文成功查询模板)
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
assessment** and **Usage examples** when the user asks for documentation,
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

## [exact skill name] 

- **Purpose:** [description]
- **When to use:** [triggers or `Not documented`]
- **Inputs:** [parameters, files, paths, or `Not documented`]
- **Usage:** [documented invocation or natural-language trigger]
- **Workflow:** [brief ordered summary or `Not documented`]
- **Resources:** [scripts, references, and assets returned by the
  inspector; say `None listed` for an empty category]
- **Environment and dependencies:** [requirements or
  `Not documented`]
- **path:** [absolute path to the SKILL.md]

## Task relevance

 [Directly relevant | Potentially relevant | No demonstrated relevance]
 [documented fact that supports the assessment, or `Not documented`]
 [clearly labeled reasoning about the author's current task, or `No task context was provided`]

## Usage examples

Provide at most three directly copyable prompts for the documented use cases
that best answer the user's question. Every example must strictly follow this
format, replacing both placeholders with actual text:

```text
/[exact skill name]: [specific requirement]
```

Use the exact Skill name and a concrete requirement supported by the Skill's
documented triggers, inputs, or workflow. Do not add examples for undocumented
capabilities.

## Limits and next step

- **Limits and safety:** [documented restrictions, warnings, or `Not documented`]
- **Next step:** [the smallest useful action the user can take now]

```

## 中文成功查询模板

当用户使用中文时，使用以下等价模板。根据用户的用语选择简体或繁体中文；省略对当前问题没有帮助的可选项。

```markdown

[在 1–3 句话内直接回答用户的问题，先给出有文档证据支持的结论。]

## [skill的名字]

- **描述：** [description]
- **何时使用：** [触发条件，或 `Not documented`]
- **输入：** [参数、文件、路径，或 `Not documented`]
- **使用方式：** [有文档记录的调用方式或自然语言触发语]
- **工作流程：** [简要步骤，或 `Not documented`]
- **相关文件：** [检查器返回的 scripts、references、assets；空类别写 `None listed`]
- **环境与依赖：** [要求，或 `Not documented`]
- **路径：** [SKILL.md 的绝对路径]

## 与当前任务的关联

 [直接相关 | 可能相关 | 没有证据表明相关]
 [支持该评估的已记录事实，或 `Not documented`]
 [明确标注、基于作者当前任务的推理，或 `未提供任务上下文`]

## 使用示例

针对最能回答用户问题的已记录使用场景，最多给出三条可以直接复制的提示词。每条示例都必须严格使用以下格式，并将两个占位符替换为实际内容：

```text
/[skill的名字]：[具体的要求]
```

使用准确的 Skill 名称与具体要求；要求必须由该 Skill 已记录的触发条件、输入或工作流程支持。不要为未记录的能力编造示例。

## 限制与下一步

- **限制与安全：** [已记录的限制、警告，或 `Not documented`]
- **下一步：** [用户现在可以采取的最小有效行动]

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
