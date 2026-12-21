# AGENTS.md

## Mandatory Initial Reading

Before modifying any code, read:
- `PROJECT_GUIDE.md` — technical project documentation and current implementation state.
- `README.md` — project usage and configuration.

Do not assume documented behavior is implemented without verifying the source code.

## Environment

- Operating system: Windows.
- Shell: PowerShell.
- Always use PowerShell-compatible commands.
- Never use Bash or Linux-specific commands (`grep`, `head`, `tail`, `sed`, `awk`, `cat`, etc.).
- Prefer PowerShell cmdlets such as `Get-Content`, `Select-String` and `Get-ChildItem`.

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