# Output Schema

Use the same result structure for local, remote, and mixed searches. The only
template choice is output language.

## Mandatory rendering rules

1. Use the Chinese template when the user's prompt is predominantly Chinese.
   Use the English template for every other prompt unless the user explicitly
   requests Chinese.
2. Render the selected language template exactly once. Local, remote, and mixed
   searches must use the same headings, fields, table columns, candidate detail
   structure, search notes, and final notices.
3. Express the search type only through `搜索方式/Search mode`, sources, counts,
   diagnostics, candidate source values, and security values. Never create
   separate Local and Remote result sections.
4. Preserve every heading, field, table column, detail-field order, scoring
   note, and final notice exactly. Do not rename, reorder, merge, or omit them.
5. Replace every bracketed placeholder. Write `无` in Chinese or `None` in
   English when a field does not apply or evidence is unavailable. Never leave
   a placeholder in the final answer.
6. The table shows a normal result-row pattern and a no-match-row pattern.
   Render exactly one mode: one or more normal rows, or the single no-match
   row; never render both. When no candidate qualifies, retain the complete
   metadata, table, search notes, scoring note, and final notice, and render
   zero candidate detail blocks.
7. Repeat the numbered candidate detail block once per reported result, in
   table rank order. Report no more than five results.
8. Show final Relevance and Documented quality scores only. Never show the
   Discovery shortlist score. Show category points and any cap that changes a
   score; write `无/none` when no cap applies.
9. Base factual claims only on inspected `SKILL.md` content or directly listed
   resources. Put every missing capability in `未记录/Not documented`.
10. Convert script and inspection failures into concise natural language in
    `搜索说明/Search notes`. Never expose internal error codes to the user.
11. Keep the invocation example on one line and use the exact Skill name:
    `$[SKILL_NAME] [CONCRETE_REQUEST]`.
12. Use these fixed search-mode values:
    - Chinese: `本地检查`, `专用来源搜索 + 静态检查`,
      `原生网络兜底 + 静态检查`, `用户提供 URL + 静态检查`, or
      `本地检查 + [REMOTE_MODE]`.
    - English: `Local inspection`,
      `Source-specific search + static inspection`,
      `Native web fallback + static inspection`,
      `User-provided URL + static inspection`, or
      `Local inspection + [REMOTE_MODE]`.

## Chinese template

````markdown
## Skill 搜索结果

- **任务：** [TASK]
- **搜索方式：** [SEARCH_MODE]
- **搜索查询：** `[QUERY_OR_无]`
- **搜索来源：** [LOCAL_PATHS_AND_OR_REMOTE_SOURCES]
- **来源执行：** [SOURCE_SCRIPT_COUNTS_OR_无]

| 排名 | Skill | 相关度 | 文档质量 | 用途 | 使用方法 | 来源 | Stars | 安全状态 |
|---:|---|---:|---:|---|---|---|---|---|
| [RANK] | `[SKILL_NAME]` | [RELEVANCE]/100 | [DOCUMENTED_QUALITY]/100 | [PURPOSE] | `$[SKILL_NAME] [CONCRETE_REQUEST]` | [ABSOLUTE_PATH_OR_URL] | [如果是github仓库则显示stars数量, 否则显示无] | [本地文件，仅检查未执行 / 远程内容，仅静态检查未安装或执行] |

[NO-MATCH ROW: `| — | 未找到符合证据要求的 Skill | — | — | — | — | — | — | 仅检查，未执行 |`]

### [RANK]. `[SKILL_NAME]`

- **推荐结论：** [强匹配 / 存在缺口但相关 / 弱或部分匹配]
- **相关度：** [RELEVANCE]/100 — 核心能力 [CORE]/40；工作流匹配 [WORKFLOW]/20；输入或产物匹配 [INPUT]/15；触发匹配 [TRIGGER]/10；环境兼容性 [ENVIRONMENT]/10；规范有效性 [VALIDITY]/5；封顶：[CAP_OR_无]
- **匹配依据：** [DIRECT_INSPECTED_EVIDENCE]
- **文档质量：** [DOCUMENTED_QUALITY]/100 — 前置信息与触发 [FRONTMATTER]/15；工作流清晰度 [CLARITY]/20；失败模式与恢复 [RECOVERY]/20；边界与禁止事项 [BOUNDARIES]/15；输入输出可执行性 [IO]/15；资源整合 [RESOURCES]/10；运行时适配 [RUNTIME]/5；封顶：[CAP_OR_无]
- **质量依据：** [DIRECT_DOCUMENTATION_EVIDENCE]
- **未记录：** [MISSING_EVIDENCE_OR_无]
- **使用方法：** `$[SKILL_NAME] [CONCRETE_REQUEST]`
- **限制：** [DOCUMENTED_LIMITS_OR_未知]
- **来源：** [ABSOLUTE_PATH_OR_URL]

> 相关度只衡量该 Skill 与当前任务的匹配程度。文档质量只衡量 `SKILL.md` 及其直接列出资源的文档证据，不代表安全性、可信度、维护状态或实际效果。

> 搜索结果仅经过内容检查，候选 Skill 均未安装或执行。对于远程候选，安装前请检查许可证、脚本、依赖及仓库可信度。
````

## English template

````markdown
## Skill search results

- **Task:** [TASK]
- **Search mode:** [SEARCH_MODE]
- **Search query:** `[QUERY_OR_None]`
- **Search sources:** [LOCAL_PATHS_AND_OR_REMOTE_SOURCES]
- **Sources attempted:** [SOURCE_SCRIPT_COUNTS_OR_None]


| Rank | Skill | Relevance | Documented quality | Purpose | How to use | Source | Stars | Security |
|---:|---|---:|---:|---|---|---|---|---|
| [RANK] | `[SKILL_NAME]` | [RELEVANCE]/100 | [DOCUMENTED_QUALITY]/100 | [PURPOSE] | `$[SKILL_NAME] [CONCRETE_REQUEST]` | [ABSOLUTE_PATH_OR_URL] | [If it's a GitHub repository, show the number of stars; otherwise, show "None"] | [Local file; inspected but not executed / Remote content; static inspection only, not installed or executed] |

[NO-MATCH ROW: `| — | No Skill met the evidence requirements | — | — | — | — | — | — | Inspected only; not executed |`]

### [RANK]. `[SKILL_NAME]`

- **Recommendation:** [Strong match / Relevant with gaps / Weak or partial match]
- **Relevance:** [RELEVANCE]/100 — Core capability [CORE]/40; workflow fit [WORKFLOW]/20; input or artifact match [INPUT]/15; trigger match [TRIGGER]/10; environment compatibility [ENVIRONMENT]/10; specification validity [VALIDITY]/5; cap: [CAP_OR_none]
- **Why it matches:** [DIRECT_INSPECTED_EVIDENCE]
- **Documented quality:** [DOCUMENTED_QUALITY]/100 — Frontmatter and triggers [FRONTMATTER]/15; workflow clarity [CLARITY]/20; failure modes and recovery [RECOVERY]/20; boundaries and prohibited actions [BOUNDARIES]/15; actionable inputs and outputs [IO]/15; resource integration [RESOURCES]/10; runtime neutrality [RUNTIME]/5; cap: [CAP_OR_none]
- **Quality evidence:** [DIRECT_DOCUMENTATION_EVIDENCE]
- **Not documented:** [MISSING_EVIDENCE_OR_None]
- **Usage:** `$[SKILL_NAME] [CONCRETE_REQUEST]`
- **Limits:** [DOCUMENTED_LIMITS_OR_Unknown]
- **Source:** [ABSOLUTE_PATH_OR_URL]

> Relevance measures only how well the Skill fits the current task. Documented quality measures only evidence in `SKILL.md` and directly listed resources; it is not a security, trust, maintenance, or performance score.

> Search results received content inspection only; candidate Skills were not installed or executed. For remote candidates, review licenses, scripts, dependencies, and repository trust before installation.
````

## Machine-readable script envelope

The inspection scripts return data for the Agent to map into the selected
template. Do not expose internal error codes from this envelope in the
user-facing response.

```json
{"status":"ok","mode":"local-inspection|remote-inspection","searched_sources":[],"fetched_count":0,"results":[{"name":"","description":"","source":"","content":"","valid":true,"warnings":[],"headings":[]}],"warnings":[],"errors":[],"network_timings":[],"execution":{}}
```

`inspect_local.py` and `inspect_remote.py` return inspected content in input or
discovery order without task scoring or ranking. For remote inspection,
`network_timings` records DNS, TCP connection, TLS, first-byte, download, and
total time in milliseconds, plus connection reuse, terminal stage, and timeout
state. `execution` records worker count and calculated time budgets.
