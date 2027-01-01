# AGENTS.md

## Mandatory Initial Reading

Before modifying any code, read:
- `PROJECT_GUIDE.md` — technical project documentation and current implementation state.
- `README.md` — project usage and configuration.

Do not assume documented behavior is implemented without verifying the source code.

### Code exploration and project tools

Use the following tools in this order, whenever available and suitable:

1. **Semantic search:** Prefer `semantic_search` for exploring code, finding implementations and understanding relationships. Use the existing project index whenever possible.
2. **MCP tools:** Use relevant MCP tools for searching, reading and editing project files. Prefer MCP file operations over shell commands, especially when editing source code or tests.
3. **Shell commands:** Use MSYS2 Bash and GNU utilities when semantic search and MCP cannot perform the required operation, or when shell commands are better suited to it (e.g. running tests, Ruff, compileall or corpus comparisons).

Before starting work, inspect available MCP tools and their descriptions. Check whether semantic search and project indexing are available before falling back to text-based searches.

Do not skip semantic search merely because `rg` is available. If semantic search is unavailable, the index is missing, or it cannot answer the specific question, use MCP search or file operations instead.

**Shell conventions:**
- Use MSYS2 Bash, not PowerShell or CMD.
- Use Bash-compatible syntax and Unix-style paths (`/d/...`).
- Prefer GNU utilities such as `rg`, `grep`, `sed`, `awk`, `find` and `fd` where appropriate.

## Conventions and Development Environment

- **OS:** Windows; shell: MSYS2 Bash (UCRT64).
- **Python:** 3.14; pytest installed globally.
- **Line endings:** All text files must use **LF (`\n`)**, never CRLF.
- **Encoding:** UTF-8.
- **Comments:** New code comments must be in English.
- **NewGRF/NFO/NML documentation:** `external_doc/` (read-only reference). Runtime tables: `grf2nml/generator/data/`.

## Git Rules

- Work only on the currently assigned branch.
- Never switch branches unless explicitly instructed.
- Never modify other branches.
- Do not discard, reset or overwrite existing user changes.
- Inspect `git status` before making changes.
- Commit only when explicitly requested.

## Code Changes

- Inspect the relevant implementation before modifying it.
- Preserve existing architecture and conventions.
- Avoid unrelated refactoring and speculative improvements.
- Do not silently change existing behavior.
- Keep changes focused on the assigned task.

## Tests and Validation

- Run relevant existing tests after modifications.
- Do not weaken, remove or rewrite tests merely to make them pass.
- Compare generated output before and after changes when relevant.
- Report exactly which tests and checks were executed.
- Never claim validation that was not actually performed.

## Communication

- Explain the problem before implementing non-trivial changes.
- Report modified files and the reason for each modification.
- Clearly distinguish verified facts from assumptions.
- Do not claim a task is complete while known issues remain.

## Token and Context Efficiency

- Keep internal task notes, progress updates and tool-facing explanations concise.
- Prefer short technical statements over lengthy narrative descriptions.
- Use standard programming abbreviations where unambiguous (e.g. func, cfg, impl, ref, ctx).
- Avoid verbose explanations of obvious operations.
- Do not repeat previously established facts or conclusions.
- Do not generate lengthy plans for straightforward tasks.
- Do not restate source code when a file path, function name or line reference is sufficient.
- When inspecting code, retrieve only the relevant sections.
- Summarize tool results instead of reproducing large outputs.
- Keep final reports brief and focused on changes, tests and remaining issues.

Do not sacrifice precision, correctness or necessary technical reasoning for brevity.

## Guidelines for Future AI Agents

1. **Read `PROJECT_GUIDE.md` before making changes.** If the architecture or mappings have changed, update this document accordingly.
2. **Verify the current implementation.** Do not assume the documentation is up to date. The code in `grf2nml/` is the source of truth.
3. **For NewGRF/NFO/NML-related topics, consult `external_doc/` first** (GRFSpecs and the four source-code reference files); runtime tables are vendored under `grf2nml/generator/data/`. Do not guess semantics.
4. **Do not create a new mechanism if a similar one already exists.** For example: bitmask formatting in `bitmask.py`, variable resolution in `variables.py`, and reference resolution in `references.py`.
5. **Use your judgement when refactoring.** You are allowed and encouraged to refactor existing code when it improves code structure, readability, maintainability, or consistency. This includes splitting large modules, extracting cohesive responsibilities into separate modules, removing duplication, and simplifying overly complex implementations. Do not limit yourself to the smallest possible changes just to avoid touching unrelated-looking code. Keep refactoring relevant to the task, preserve existing behaviour unless intentionally changing it is required, and ensure the test suite remains green.
6. **Never weaken or remove tests.** Add tests for new behavior. Tests should assert the exact generated NML output.
7. **Verify the generated NML**, not just the unit test results. Run `convert()` on representative input and inspect the generated output.
8. **Do not present planned functionality as implemented.** Describe only what is actually supported by the code.
9. **Update `PROJECT_GUIDE.md` after significant changes** if the architecture, data flow, mappings, or assumptions have changed.

