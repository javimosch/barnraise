# CLI spec conformance

Checked 2026-11-27 against each `PROTOCOL.md`:
[output](https://github.com/javimosch/cli-output-spec) 1.0 (`6698169`),
[guide](https://github.com/javimosch/cli-guide-spec) 1.0 (`e2196dd`) and
[update](https://github.com/javimosch/cli-update-spec) 1.1, §6 only (`5cbe055`).

Two kinds of evidence: the black-box
[cli-spec-conformance](https://github.com/javimosch/cli-spec-conformance) checker
(`f12bf85`, 19 of 19 on output and guide), and this clause-by-clause reading,
backed by tests in `tests/`. The checker covers only part of each spec: the first
reading found four gaps while the checker passed.

## Output

| Clause | State | Notes |
|---|---|---|
| §1 data on stdout, context on stderr | meets | Long fetches report progress on stderr |
| §1 parseable, no ANSI | meets | JSON by default; `guide --human` is Markdown |
| §1 `version` field (SHOULD) | meets, one exception | Results carry the format version `1.0`. In `version`, `help-json` and `guide`, `version` is the tool's, as the guide spec requires; `version` adds `format` |
| §2 exit code ranges | meets for errors barnraise raises | See the gap below |
| §3 typed errors, code matches exit | meets | Validated against `error.schema.json` for sample errors; valid UTF-8 for hostile arguments |
| §3 suggestions (SHOULD) | partly | Present where there is a next step; some are instructions rather than a command, and some lists are empty |
| §3 no internal retries | meets | A lost post is checked on the next run the user starts |
| §4 `help-json`: commands, args, flags, auth, exit codes, env | meets | Tests compare exit codes and variables with the source |
| §5 formats | meets | JSON everywhere; `--json` accepted. No CSV |
| §6 non-interactive | meets | barnraise never prompts; `--yes` never approves a post |

**Gap (§2, "internal / bug" 110–119):** barnraise is built with `--safe`, so an
out-of-range access stops it instead of reading memory. Such a fault is reported
by the machin runtime as plain `panic:` text with exit code 1, not as a typed
error with code 110. Without `--safe`, a test program crashed with exit 139 and
no message. A typed error needs a hook in machin.

## Guide

| Clause | State | Notes |
|---|---|---|
| §1 required fields | meets | `guide.schema.json` lists a literal `<tool>` key as required, so no real tool validates unchanged. With `barnraise` in its place, the guide validates |
| §2 JSON by default, `--human`, exit 0, no other arguments | meets | Global `--json`, `--yes`, `--no-interactive` are accepted |
| §2 embedded, no network | meets | Runs with an empty environment |
| §2 advertised in `help` and `help-json` | meets | `help` and `--help` print the catalog |
| §3 HTTP endpoints | not applicable | No server |
| §4 same version as `version` | meets | |

## Update, §6 self-install only

| Clause | State | Notes |
|---|---|---|
| copy of the running binary, executable, default `~/.local/bin`, `--prefix` | meets | |
| idempotent; no `sudo`; no profile or PATH edits | meets | |
| permission failure exits 90; JSON results | meets | A folder at the target path exits 94 |
| uninstall is a no-op when absent, removes only the binary | meets | No `--purge` |

The rest of the update spec is planned for v0.2.
