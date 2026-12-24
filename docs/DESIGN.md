# Mnemo Design v0.4

English | [简体中文](DESIGN.zh-CN.md)

> 2026-12-21 · Status: **P1 done**: version 0.1.0, package `mnemo-agents`, not yet published on PyPI. Acceptance results: [ACCEPTANCE.md](ACCEPTANCE.md). Implementation order in §10.

## 0. In one sentence

Mnemo lets coding agents share one set of memories and handoff state across all your projects. Claude Code, Codex and Antigravity CLI (agy) are supported out of the box; any other MCP-capable agent can connect.

Memories stay as plain markdown files where they already live. Mnemo adds one entry point to find, read, write and hand off: a local MCP server, plus a CLI of the same name.

## 1. Goals and acceptance

### Problems

1. **Switching agents means amnesia.** Each agent keeps its own memory, or none. What Claude Code learned about a project is invisible to Codex.
2. **Global preferences get copied into every project and drift.** The same "how I work" note ends up in several projects, in several versions.
3. **Handoff happens after the fact.** To pick up another agent's work, you dig through its transcripts, in its private format.

### North star

Any agent entering any project knows three things from its first reply, without the user re-explaining:

- who the user is and how they work;
- this project's conventions and key facts;
- where the last session stopped and what comes next.

### Acceptance

| # | Criterion | How to check |
|---|---|---|
| V1 Consistent | In the same project, Claude Code, Codex and agy start with the same global layer and the same project state | Open one session in each; compare what was injected at start |
| V2 Handoff | Agent A stops halfway; agent B's first reply says where A stopped and what's next | Run in a notes-style project and in a code project, with no extra context from the user |
| V3 No drift | A global preference changed once takes effect in every agent's next session | Edit one line of `global.md`; ask each agent |
| V4 Light | Warm-cache search under 200 ms on ~1,400 memory files; session-start injection under 4 KB | Measure |
| V5 Portable | Works with no config file, on a machine with any subset of the built-in agents; `install` touches nothing for agents that aren't there | Fresh macOS and Linux machines (or containers), each with a different subset of agents |

## 2. Decisions

| # | Decision | Choice | Rejected, and why |
|---|---|---|---|
| D1 | Where memories live | **In place.** A project's memory store is a directory of markdown files in Claude Code's format. When Claude Code is installed, it is that project's Claude memory directory, so Claude's native auto-memory and Mnemo share one set of files; otherwise it is `~/.mnemo/projects/<slug>/memory/` | A central store with migration: Claude's native memory keeps writing its own directory, which gives two sources of truth |
| D2 | Where handoff state lives | **Centrally**, in `~/.mnemo/projects/<slug>/state.md`: one page per project, overwritten on change | In the project repo: touches every repo and dirties `git status`. In Claude's memory directory: Claude may rewrite it while tidying its memories |
| D3 | Shape of the global layer | **One short canonical file**, `~/.mnemo/global.md` (8 KB max), included by every agent's global instructions. Agents can only propose changes through an inbox; the user merges them | The full set of user/feedback memories: exceeds agy's 24 KB per-file limit and its total rule budget |
| D4 | Search | **Pure-Python full scan at query time** (benchmarks in Appendix A). Returns candidates; the calling model decides what to read | ripgrep: an extra dependency for no real gain. An index or vector store: unneeded at this scale; revisit at 10× the volume or if recall is visibly poor |
| D5 | Concurrency | **Advisory leases** that warn but never block (P2). Every write is an atomic replace. Writing an entry and its MEMORY.md line takes one file lock, and re-checks the index's mtime before replacing it. state.md is rewritten whole and needs no lock, but `update_state` won't replace a page that changed after the session last saw it (§4.3) | Hard locks: deadlocks, expiry, and stale locks after a crash |
| D6 | Read at start, write at end, project detection | **Start**: a hook where the agent has one; otherwise the instruction in the global layer. **End**: the instruction, for every agent. **Project**: every tool takes an explicit `project` | A Stop hook that forces write-back: an extra round on every stop |
| D7 | Stack | **Python ≥ 3.11 and the official MCP SDK** (v2, `MCPServer`), over stdio. Published on PyPI and installed with `uv tool install` or `pipx`; the command is `mnemo` | TypeScript or Rust: no clear benefit |
| D8 | Agent support | **An adapter table**: one data entry per agent (global instruction file, how it includes the global layer, MCP registration, hook config and output format, native memory location). Adding an agent means adding an entry | A plugin system: more machinery than a data table needs |
| D9 | Runtime language | **Follow the OS locale** for text that agents read (§4.5). P1 ships English and Chinese; anything else falls back to English | English only: agents of non-English users get mixed-language context. A full i18n framework: overkill for a few dozen strings |
| D10 | Platforms | **macOS and Linux** in P1 | Windows: file locking and paths differ; later |

## 3. Built-in agents: integration points

Checked against the official docs on 2026-12-20 (Appendix B).

| | Claude Code | Codex | agy |
|---|---|---|---|
| Global instructions | `~/.claude/CLAUDE.md`, supports `@` imports | `~/.codex/AGENTS.md`, 32 KiB cap | `~/.gemini/AGENTS.md`, 24 KB per file |
| Project instructions | `CLAUDE.md` | `AGENTS.md` (searched from the git root down) | `AGENTS.md` / `GEMINI.md` |
| Native memory | `~/.claude/projects/<slug>/memory/*.md` | A separate memories feature; Mnemo doesn't read it | None |
| Transcripts | `~/.claude/projects/<slug>/*.jsonl` | `~/.codex/sessions/YYYY/…/*.jsonl` plus `session_index.jsonl` | `~/.gemini/antigravity-cli/conversations/<id>.db` (SQLite) |
| MCP registration | `claude mcp add --scope user` | `codex mcp add` | `agy mcp add` |
| Hooks | `~/.claude/settings.json`: SessionStart stdout goes into context | `~/.codex/hooks.json`: SessionStart stdout becomes developer context; must be trusted once via `/hooks` | `~/.gemini/config/hooks.json`: SessionStart injects through `injectSteps` |

Takeaways:

- All three support MCP, so MCP is the only channel that reaches every agent with one implementation.
- All three can inject context at session start through a hook. Writing back at the end and searching mid-session rely on instructions everywhere.
- Other agents connect through MCP alone: they register `mnemo serve --agent <name>` and include `~/.mnemo/global.md` in their own instructions. Without a hook, the global-layer instruction makes them call `get_state` first.

## 4. Architecture

```
   Claude Code        Codex            agy          other MCP agents
       │                │               │                  │
       ├─ SessionStart hook: mnemo session-start (built-in adapters)
       └─ MCP: recall / read / remember / get_state / update_state (all)
                                │
       ┌──── mnemo serve --agent <name> (stdio, one process per agent) ────┐
       │ project resolution │ memory store │ search │ handoff │ adapters │ text │
       └───────┬───────────────────────┬──────────────────────────┬────────┘
               ▼                       ▼                          ▼
     ~/.mnemo/global.md      project memory store (in place)   ~/.mnemo/projects/<slug>/
        global layer          Claude's memory dir, or            state.md  task layer
                              ~/.mnemo/projects/<slug>/memory/
```

| Layer | Content | Size | Mechanism |
|---|---|---|---|
| Global | Who the user is, how they work, hard rules, Mnemo usage conventions | 8 KB max, needed every session | One canonical file, included by each agent's global instructions. Needs no server |
| Project | Each project's decisions, conventions and pitfalls | Hundreds to thousands of entries; can't all be loaded | `recall` / `read` / `remember`, on demand |
| Task | Where the work stands, who is on it | One page per project | `get_state` / `update_state`; injected at start by the hook |

### 4.1 Global layer

- **Canonical file and inclusion.** The canonical file is `~/.mnemo/global.md`. It is personal data and never goes in the repo. How each built-in agent includes it:
  - Claude Code: one line, `@~/.mnemo/global.md`, in `~/.claude/CLAUDE.md`.
  - Codex and agy: a generated section in their global instruction file, between `<!-- mnemo:begin -->` and `<!-- mnemo:end -->`, holding a copy of the canonical file. The line that says it is a copy is always English: agents with different locales share these files, and a translated line would be rewritten each time another agent starts. Everything outside the markers is left alone. No symlinks: users often already have content in these files, and symlinks need extra permissions on Windows.
  - Other agents include or read `~/.mnemo/global.md` themselves.
- **Sync.** On every mnemo start (`serve`, `session-start`) and every `get_state`, Mnemo compares each generated section with the canonical file and rewrites the section if they differ. It compares content, not mtime, because the rest of the file may be edited too. Changes reach each agent in its next session. `mnemo sync` does the same on demand.
- **Template.** If `global.md` doesn't exist, `install` creates it from a template in the user's locale: empty sections for who I am, how I work, hard rules and design principles, followed by the usage conventions below. The first line says that this file wins over project memories when they conflict, since projects may still hold stale copies of global preferences.
- **Usage conventions.** This is the "instruction" from D6. Draft of the English version:

  ```markdown
  ## Memory and handoff (Mnemo)
  - Starting: if you don't see a "Mnemo handoff" section at the start, call mnemo.get_state(project=<current project path>) first.
  - If the start says the global inbox has items to merge, mention it to the user in your first reply.
  - Need background: call mnemo.recall, pick the relevant hits by description, then mnemo.read them.
    Pass several space-separated keywords, including synonyms in each language your memories use.
    Search the current project only, unless you explicitly decide to search across projects.
  - Worth remembering long-term: mnemo.remember. The same name overwrites; record the current state only.
    The name is the file name; to update an entry, reuse the name recall returned.
    Agents whose native memory writes the same files (Claude Code) can keep using it.
  - Changing a global preference: remember(scope=global). It goes to the inbox until the user merges it.
  - Before you stop: call mnemo.update_state and rewrite all four sections
    (doing / stopped at / next / open questions); drop anything outdated.
  - Taking over: the other agent's last reply is a lead, not a conclusion; stay read-only while it is still running;
    memories may be stale, so verify before relying on them; never repeat secrets.
  ```

- **Writes.** `remember(scope=global)` only appends to `~/.mnemo/global.inbox.md`. The global layer reaches every agent's context, so this is the one place with a human gate. While the inbox is not empty, session-start adds one line about it so it isn't forgotten (§7).

### 4.2 Project layer

- **Project resolution.** `project` is a path, or a bare directory name under one of the configured `roots`. Mnemo resolves it to one directory:
  1. A bare name is looked up, case-insensitively, among the direct children of each root. If it isn't found, Mnemo returns an error listing close matches. Without `roots`, pass a path.
  2. `$HOME`, each root, and their ancestors are never projects; Mnemo returns an error. Neither is a folder inside the system temp directory (`$TMPDIR`, `/tmp`, `/var/tmp`) and outside `$HOME`: scripted agent runs and scratchpads work there, and a handoff for a throwaway folder is clutter.
  3. The ceiling is whichever is nearest to the path: the git root, or the root's direct child (when the path is under a root). A git root at `$HOME` or above doesn't count. With neither, the path itself is the ceiling.
  4. Walk up from the path to the ceiling; the first directory that already has a memory store is the project. This finds subprojects with their own memories, like `mono/app`, without crossing project boundaries. If none has one, the ceiling is the project.
  5. The slug follows Claude Code's rule: every non-alphanumeric character of the absolute path becomes `-`.
- **Read sources.**
  - `scope=project`: the project's memory store, excluding `_archive/`. If both locations from D1 exist (Claude Code was installed later), both are read. New entries go to Claude's; an entry that already exists is overwritten where it is, so a project never holds two copies of one name.
  - `scope=global`: the `user` and `feedback` entries in the directories listed in `global_sources` (config). Empty by default. `global.md` itself is already in context and isn't searched.
  - `scope=all`: every project memory store, skipping those of non-projects (step 2), plus the read-only directories in `extra_sources` (config), such as another agent's own memory.
- **Entry identity.** An entry is identified by its file name without `.md`; "name" below always means that. The frontmatter `name` is not used for identity, because Claude Code's own files often don't match their file names (Appendix A).
- **Write rules.**
  - `remember` writes `<name>.md` into the project's store; names must match `[a-z0-9_-]+`, and `memory` is reserved for `MEMORY.md`. Format in §5.2.
  - The same name overwrites: write a temp file, then replace atomically.
  - Then update the entry's line in MEMORY.md. One file lock covers both steps, so when two agents save the same name at once, the file and its index line both end with the last one. The lock only stops other Mnemo processes, not Claude Code's native writes, so Mnemo re-checks MEMORY.md's mtime just before replacing; if it changed, Mnemo re-reads the file and redoes the edit. If it keeps changing, the agent is told the entry is saved but its index line isn't, and to save it again.
  - If the project has no store yet, Mnemo creates one.
- **Provenance.** Mnemo writes an `agent` field. Entries without one count as written by Claude Code's native memory.

### 4.3 Task layer (handoff)

- **`state.md`.** One page per project; format in §5.3. `update_state` rewrites the whole page; all four sections are required and may be empty. There is no per-section merge: merging leaves the previous agent's stale sections under a fresh timestamp, where they look current. Every write is an atomic replace, so no lock is needed.
- **No blind overwrite.** When two agents work on one project, the later rewrite would drop what the other just saved; this happened in the trial. So each MCP server process, one per agent session, remembers the mtime of the page it last read or wrote, or its own start time before that. If the page is newer, `update_state` saves nothing and returns an error with the current page; the agent merges it and calls again. This lives in memory only. `mnemo state` on the command line runs once and has no session, so it doesn't check.
- **Injection at start.** Produced by `mnemo session-start`; see §7.
- **Write-back at end.** By instruction, not forced by a Stop hook.
- **Fallback: `recover` (P2).**
  - For cases with no chance to write state, such as an exhausted quota or a crash.
  - Reads the agents' transcripts, read-only, and writes a handoff brief. One reader per built-in agent: Claude Code (jsonl), Codex (jsonl), agy (SQLite).
  - Rules: the last reply is a lead, not a conclusion; stay read-only while the other agent is still running; memories may be stale, so verify first; mask secrets.

### 4.4 Mnemo makes no judgments

Mnemo never calls an LLM. Which memories are relevant, and whether to trust them, is up to the calling agent. Mnemo only gathers candidates broadly, reads and writes files, and measures time and counts.

### 4.5 Runtime language

- Text that agents read follows the OS locale: the session-start injection, state.md headings, MCP tool descriptions, and the `global.md` template. Error messages and CLI output stay in English.
- Locale lookup: `LC_ALL`, then `LC_MESSAGES`, then `LANG`. `zh*` means Chinese; anything else means English. `language` in config.toml overrides it.
- Hooks and MCP servers inherit the agent's environment, which may have no locale variables, for example when the agent was launched from a GUI. They then fall back to English; setting `language` fixes that.
- P1 ships two plain string tables, `en` and `zh`. Adding a language means adding a table.
- Nothing parses state.md headings, so switching languages breaks nothing; the next `update_state` rewrites the page.
- Memory content is whatever agents write. Mnemo doesn't translate it.

## 5. Data layout and file formats

### 5.1 `~/.mnemo/`

```
~/.mnemo/
  config.toml           optional, see below
  global.md             canonical global layer (8 KB max)
  global.inbox.md       global-layer proposals from agents, waiting for the user
  projects/<slug>/
    state.md            handoff state
    memory/             project memories, when Claude Code isn't installed
    lease.json          lease (P2)
  locks/                one lock file per memory store, taken while writing an entry and its MEMORY.md line
  backups/<timestamp>-<command>/  files backed up by install / uninstall, with manifest.json
```

Every key in `config.toml` is optional, and Mnemo runs without the file:

```toml
roots = ["~/code"]          # where projects live: enables bare-name lookup and caps project resolution
language = "zh"             # overrides the OS locale: en or zh
global_sources = []         # memory dirs whose user/feedback entries back scope=global
extra_sources = []          # read-only memory dirs added to scope=all
```

### 5.2 Memory entry

Compatible with Claude Code's format, with two extra fields under `metadata`. On write, the frontmatter `name` equals the file name:

```markdown
---
name: data_fix_location
description: data_fix scripts go in scripts/data_fix/, not migrations
metadata:
  type: feedback
  agent: codex
  modified: 2026-12-20T22:30:00+08:00
---
<body: why / how to apply>
```

On read, `type` may be top-level or under `metadata`; both are accepted. Files without frontmatter are still searched, with an empty description and type.

MEMORY.md index lines look like `- [<name>](<name>.md) — <description>`. Mnemo finds an existing line by the file name in its link and replaces it; if there is none, it appends the line at the end.

### 5.3 `state.md`

Headings follow the runtime language (§4.5):

```markdown
---
project: /home/alice/code/shop
updated: 2026-12-20T22:30:00+08:00
agent: codex
---
## Doing
## Stopped at
## Next
## Open questions
```

## 6. Interface

### MCP tools

The caller's identity is fixed at registration, `mnemo serve --agent <name>`, so tools don't take it as a parameter. Any name works; built-in adapter names only matter for install and session-start output.

| Tool | Phase | Input | Output |
|---|---|---|---|
| `recall` | P1 | `query`, space-separated keywords; `project` (required; only `scope=project` uses it); `scope`, default `project` | Up to 20 candidates, each with name, description, type, agent, modified time and path. Scoring: each keyword is a case-insensitive substring match; a hit in the name (file name or frontmatter `name`) scores 3, in the description 2, in the body 1; keyword scores add up; ties go to the most recently modified |
| `read` | P1 | `path`, which must be inside a known source; or `name` plus `project` | Full text |
| `remember` | P1 | `name` (file name without `.md`), `description`, `type` (`user`, `feedback`, `project` or `reference`, as in Claude Code), `body`; `project`; `scope`, `project` (default) or `global` | Path written; for `scope=global`, "added to inbox" |
| `get_state` | P1 | `project` | Full state.md, or "no handoff yet" |
| `update_state` | P1 | `project`; `doing`, `stopped_at`, `next`, `open_questions`, all required, may be empty; rewrites the whole page | Full text as written; if the page changed after this session last saw it, an error with the current page, and nothing is saved |
| `claim` / `release` | P2 | `project`, `intent`, `ttl` (default 2h) | Lease info |
| `recover` | P2 | `project`, optional `agent` | Path of the handoff brief |

### CLI

| Command | Purpose |
|---|---|
| `mnemo serve --agent <name>` | Start the MCP server (stdio) |
| `mnemo session-start --agent <name>` | Print the session-start injection, for hooks |
| `mnemo recall <query> [--scope …]`, `mnemo state [--agent …] [--doing … --stopped-at … --next … --open-questions …]` | Same as the MCP tools; for debugging and for agents without MCP. Both take `--project`, default the current directory. `state` with any field rewrites the whole page, and fields left out are written empty |
| `mnemo sync` | Refresh the generated global sections in agents' instruction files. Normally automatic (§4.1); this runs it on demand |
| `mnemo install [--dry-run]` / `mnemo uninstall [--dry-run]` | Configure or unconfigure the agents found on this machine; see §8 |

## 7. Session-start injection

- **Which project.** Read the hook's input JSON from stdin and take `cwd`; failing that, use the process's working directory. Resolve it per §4.2. If it isn't a project (say, the agent started in `$HOME` or in a root), print nothing and exit 0, so session start is never blocked.
- **Content.** At most 4 KB, assembled in this order. The title, the inbox line and the hint are always included. A handoff too long for the room left is cut, never mid-character, and ends with a line pointing to `get_state` for the whole page:
  1. Title line: `## Mnemo handoff · <project name> (<path>)`.
  2. The full state.md, including `updated` and `agent` from its frontmatter so the next agent can judge how fresh it is; or "No handoff yet".
  3. Lease notice (P2).
  4. If the global inbox isn't empty, one line: "Global inbox: N items to merge".
  5. Codex and agy get up to 30 whole lines from the project's MEMORY.md files, leaving room for the hint below. When both stores have an index, the preview starts with Claude Code's and uses any remaining space for Mnemo's. Claude Code loads its own index, so it isn't repeated.
  6. One-line hint: "Details: mnemo.recall(project=…); before you stop: mnemo.update_state."
- **Fast start.** session-start runs at every session start, so this path doesn't import the MCP SDK; it uses the standard library only.
- **Output format per adapter:**

| Agent | Format |
|---|---|
| Claude Code | Plain text on stdout |
| Codex | Plain text on stdout |
| agy | JSON: `{"injectSteps":[{"systemMessage":{"systemMessage":"<content>"}}]}`, the only documented form (checked against the official docs on 2026-12-21) |
| Others | No hook; the global-layer instruction makes them call `get_state` first |

## 8. Install and uninstall

`mnemo install --dry-run` lists every change first; `mnemo install` then applies them. Only agents found on the machine are touched: their CLI is on `PATH` (registering MCP needs it). Agent CLIs are called by absolute path, and the hooks and MCP registrations use the absolute path of the `mnemo` found on `PATH`.

| Target | Change | How |
|---|---|---|
| Mnemo | Create `~/.mnemo/`; create `global.md` from the template if missing | Direct file writes. Mnemo itself is installed beforehand with `uv tool install` or `pipx` |
| Claude Code | Add `@~/.mnemo/global.md` to `~/.claude/CLAUDE.md`; register MCP; merge a SessionStart hook into `~/.claude/settings.json` | `claude mcp add --scope user mnemo -- mnemo serve --agent claude` |
| Codex | Add the generated section to `~/.codex/AGENTS.md`; register MCP; merge a SessionStart hook into `~/.codex/hooks.json` | `codex mcp add mnemo -- mnemo serve --agent codex`; the user then trusts the hook once with `/hooks` in Codex |
| agy | Add the generated section to `~/.gemini/AGENTS.md`; register MCP; merge a SessionStart hook into `~/.gemini/config/hooks.json` | `agy mcp add mnemo -- mnemo serve --agent agy`. The `--` keeps agy from reading `--agent` as its own flag (checked) |

- **Backup.** Every file is copied to `~/.mnemo/backups/<timestamp>-<command>/` before it changes, including the files the agents' own `mcp add` / `mcp remove` edit (`~/.claude.json`, `~/.codex/config.toml`, `~/.gemini/config/mcp_config.json`). `manifest.json` records each file's path, the change made, and whether the file existed before.
- **Re-running.** Each MCP registration is `mcp remove` (a missing entry is fine) followed by `mcp add`, since Claude Code's `add` refuses an existing name. Running `install` again changes no file that is already set up and picks up a new `mnemo` path.
- **Uninstall.** Removes exactly what install added: the marker sections, the `@` line, hook entries whose command is `mnemo session-start`, and the MCP registrations (through each agent's `mcp remove`). Edits the user made after install survive. A file that install created is left empty (`{}` for JSON) rather than deleted, since Mnemo can't tell it from a file the user had left empty. Backups are a safety net for manual restore and are never copied back blindly.
- **Write scope.**
  - At runtime Mnemo writes only to `~/.mnemo/`, project memory stores (never those of `$HOME` or a root), and the generated sections in agents' global instruction files.
  - `install` and `uninstall` write only the files in the table above, only for agents that are present, and only after backing them up.
  - Nothing else. In particular, Mnemo never writes inside project directories, and agents' transcripts and internal databases are read-only.

## 9. Code layout and size

```
mnemo/
  pyproject.toml          only dependency: the official mcp SDK
  src/mnemo/
    config.py             optional settings (config.toml), home paths      ~40 lines
    project.py            project resolution, slug                         ~70 lines
    store.py              frontmatter parsing, atomic write, index lines   ~150 lines
    search.py             full scan and scoring                            ~80 lines
    state.py              state.md read/write                              ~50 lines
    server.py             the 5 MCP tools                                  ~120 lines
    cli.py                command-line entry                               ~100 lines
    hooks.py              session-start content, per-adapter output        ~70 lines
    agents.py             adapter table                                    ~60 lines
    sync.py               generated global sections                        ~50 lines
    text.py               locale lookup, en/zh string tables               ~100 lines
    install.py            install, uninstall, backups                      ~220 lines
  tests/
    fixtures/             fake data only, never real memories
```

The P1 estimate is about 1,110 lines. It is a reference, not a cap: if the real number is much higher, check against KISS for things the design doesn't call for.

All paths derive from `~`; there are no path settings. Tests point `HOME` at a temp directory holding the fixtures, so they never touch real data.

## 10. P1 steps

| Step | Work | Done when |
|---|---|---|
| 1 | Skeleton: pyproject, project resolution, memory reading and search | `mnemo recall` finds real memories on a dev machine and meets V4 |
| 2 | Writes: `remember`, state read/write, atomic replace, index lock with mtime re-check | Unit tests pass with `HOME` pointed at a temp fixtures directory; no real memory touched |
| 3 | MCP server, session-start with per-adapter output, adapter table, en/zh text | Registered in Claude Code through the repo's `.mcp.json` (project scope), all 5 tools callable; `~/.claude.json` untouched |
| 4 | Install: generated sections and sync, `global.md` template, `install --dry-run` list → **maintainer review** → `install` | Built-in agents configured on a dev machine; `uninstall` removes everything Mnemo added |
| 5 | Acceptance V1–V5 | Results written up in `docs/`, with no personal data |
| 6 | Release: pick a free PyPI name (`mnemo` is taken), README quick start, license | `uv tool install <package>` then `mnemo install` works on a clean machine |

## 11. Non-goals

- Merging agents' transcripts. Handoff relies on state.md and on `recover` briefs.
- Vector search, a web UI, cross-machine sync (single machine only).
- Replacing agents' native memory. Claude Code's auto-memory keeps running on the same files Mnemo reads and writes.
- A task board.
- A plugin system (D8) or an i18n framework (D9).
- Calling an LLM (§4.4).

## 12. Risks

| Risk | Mitigation |
|---|---|
| Claude Code changes its memory directory path or format | Identity is the file name; frontmatter only needs `description` and `type`; path rules live in `project.py` |
| Codex and agy transcript formats are private and may change | Only `recover` (P2) reads them; it's a fallback, so breaking it doesn't affect the main path |
| Several agents, or Claude Code's native memory, write the same file at once | Atomic replace; one file lock per store over an entry and its MEMORY.md line stops other Mnemo processes, and an mtime re-check before replacing catches Claude Code's native writes; `update_state` refuses to replace a state.md the session hasn't seen (§4.3) |
| The global layer outgrows the context budget | Canonical file 8 KB max; injection 4 KB max |
| `global.md` conflicts with stale copies in project memories | The canonical file states that it wins |
| Memory quality varies across agents | Each entry records its agent; stale entries get overwritten on sight; global changes go through the inbox |
| Large projects return many candidates | `recall` returns at most 20, ranked |
| Long MEMORY.md: per Claude Code's docs, only the first 200 lines load at start, so entries appended at the end aren't seen there | P1 relies on `recall`; P3 reports over-long indexes |
| Queries in languages written without spaces (Chinese, Japanese) aren't tokenized | Instructions and tool descriptions ask for several space-separated keywords |
| Codex's hook hasn't been trusted yet | Falls back to the instruction: call `get_state` first |
| The cold first search takes ~0.4 s | Acceptable; add caching only if it hurts in practice |
| Hooks and MCP servers see no locale variables | English fallback; `language` in config.toml |
| Mnemo edits part of the user's global instruction files | Only between its markers, after a backup; uninstall removes just that section |

## 13. Phases

| Phase | Scope | Acceptance |
|---|---|---|
| P1 Minimal loop | Global layer and sync; the 5 MCP tools; SessionStart hooks for the built-in agents; install/uninstall; en/zh text; PyPI release | V1, V3, V4, V5; V2 in one project |
| P2 Handoff fallback | `recover` with a reader per built-in agent; leases | V2 in a code project |
| P3 Memory hygiene | Report entries duplicated across projects, and MEMORY.md indexes over 200 lines; the user or an agent decides what to merge | The report lists every duplicate name and every over-long index |

## Appendix A: Benchmarks and real-world data

Measured on the author's machine on 2026-12-20 (macOS, Python 3.13):

- Pure-Python full scan of ~1,400 memory files (3.6 M characters): 54 ms warm, 396 ms cold.
- Of ~1,000 Claude Code memory files, 45% had a frontmatter `name` different from the file name: some differ only by `_` versus `-`, others are free-form titles. `type` appeared both top-level and under `metadata`. Hence the rule in §4.2 that the file name is the identity.

## Appendix B: References

- Claude Code hooks: https://code.claude.com/docs/en/hooks
- Codex hooks, AGENTS.md, skills, MCP: https://learn.chatgpt.com/codex/hooks , /codex/agent-configuration/agents-md , /codex/build-skills , /codex/extend/mcp
- Antigravity hooks, rules, MCP: https://antigravity.google/docs/hooks , /docs/rules , /docs/mcp
- Antigravity terms for third-party use: https://antigravity.google/docs/faq
