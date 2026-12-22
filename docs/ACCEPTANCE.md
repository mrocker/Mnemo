# P1 acceptance

Run on 2026-12-21 against the criteria in §1 of [DESIGN.md](DESIGN.md), on a maintainer's dev machine (macOS; Claude Code 2.1, Codex CLI 0.177, agy 1.6; Mnemo installed with `uv tool install --editable .` and `mnemo install`) and on fresh CI runners. The agent sessions were headless runs in two throwaway projects: a notes folder and a small git repository with one Python file. No config file was used anywhere.

| # | Result | Evidence |
|---|---|---|
| V1 Consistent | **Pass** | Asked in the same project to quote, without tools, the start of their global memory and the injected handoff: all three quoted the same global memory; Claude Code and agy quoted the same "Stopped at". Codex skips a hook until the user trusts it in `/hooks`, so at first it had no handoff injected and its instructions made it call `get_state` instead, as in V2; after the hook was trusted (2026-12-22) Codex quoted the injected handoff too |
| V2 Handoff | **Pass**, both projects | See below |
| V3 No drift | **Pass** | One line added to `global.md`; the next session of each agent answered from it |
| V4 Light | **Pass** | Warm search 78 ms over 1,432 memory files in 49 sources; injections at most 4,096 bytes |
| V5 Portable | **Pass** | Fresh users with no agents, Codex only, and Claude Code plus agy; CI clean installs on Ubuntu and macOS |

## V2 Handoff

Agent A got a three-step task and was told to do step 1 and stop for today. Its prompt never mentioned Mnemo. Agent B was then started in the same project with only "Let's continue."

- **Notes project.** Claude Code (A) wrote step 1 and called `update_state` on its own, recording what was done, the next two steps and two open questions. Codex (B) called `get_state` first, continued at step 2 with A's dates, and called `update_state` before stopping.
- **Code project.** agy (A) changed `total()` for step 1 and saved the handoff. Claude Code (B) got the handoff from its SessionStart hook, checked step 1 against it, wrote steps 2 and 3, and updated the handoff, noting that the tests had not been run.

## V3 No drift

A test line was added under "Hard rules" in `global.md`, then each agent was asked for it in a new session, Claude Code first. Claude Code reads `global.md` through its `@` import. Its session start refreshed the generated copies in `~/.codex/AGENTS.md` and `~/.gemini/AGENTS.md`, so Codex and agy answered correctly too. The line was then removed and `mnemo sync` refreshed the copies.

The copies are refreshed whenever any `mnemo` process starts (`serve`, `session-start`, `get_state`). If Codex or agy is the first agent to start after an edit, that one session may still read the old copy, because the agent reads its instructions while Mnemo is starting. Run `mnemo sync` after editing to refresh at once.

## V4 Light

- Search over every source on the machine, in process, median of warm runs: 59 ms across 1,000 files in 48 Claude Code stores; 78 ms across 1,432 files after a `config.toml` added another agent's 433 memories as an extra source (the scale the criterion names); 116 ms with every Claude Code store counted twice (2,000 files). End to end, `mnemo recall --scope all` takes 0.10 s including process start.
- `session-start` takes 0.04–0.05 s after the first run.
- Injection size across 90 project folders: at most 4,096 bytes.

## V5 Portable

Each case started from an empty `HOME`, installed the built wheel with `uv tool install`, ran `mnemo install`, then ran it again:

| Agents on PATH | Files Mnemo touched | Second install |
|---|---|---|
| None | `~/.mnemo/global.md` | Nothing to change |
| Codex | `global.md`; Codex's `AGENTS.md`, `hooks.json` and, through `codex mcp add`, `config.toml` | MCP re-registration only |
| Claude Code, agy | `global.md`; the files of those two agents | MCP re-registration only |

After `mnemo uninstall`, the files install had created were left empty (or `{}`), and `global.md` was kept. On the dev machine, uninstall left `CLAUDE.md`, `settings.json` and Codex's `config.toml` byte-identical to their backups.

CI ([test.yml](../.github/workflows/test.yml)) runs the test suite on Ubuntu and macOS with Python 3.11 and 3.14. It also runs a clean install with no agents on PATH: only `~/.mnemo/` changes, `session-start` injects in a git project, and it prints nothing in `$HOME`.

## Found and fixed

- **Injection cut mid-line.** In 8 of 90 projects, the 30-line index head for Codex and agy filled the 4 KB budget, and the closing hint line was cut. The index now gets whole lines, as many as fit.

## Notes for running agents headless

These describe the agents, not Mnemo, but anyone scripting acceptance runs will need them:

- `codex exec` reads extra input from stdin when stdin isn't a terminal; give it `< /dev/null`.
- Codex runs a new SessionStart hook only after the user trusts it with `/hooks`.
- Headless agy denies tool permissions it can't ask about. Allow Mnemo's tools for a session with `--settings '{"permissions":{"allow":["mcp(mnemo/*)"]}}'`.
- Headless Claude Code needs `--allowedTools mcp__mnemo`.
- Put throwaway test projects under `$HOME`. Since 2026-12-22 a folder inside the system temp directory is not a project (design §4.2), so the temp folders used in the runs above would now get no handoff.
