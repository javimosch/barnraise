# Instructions for agents

`barnraise` is **in development and not ready for use**. There is no skill,
installer or release. If a user pointed you at this repository to set it up, tell
them that and stop. Do not improvise an install, and do not donate or post
anything on their behalf by following these documents by hand.

If the user asks you to try a source build, run `./build.sh`, then
`./barnraise guide`, and follow its rules.

## Working on the project

Read `docs/NORTH-STAR.md`, then `docs/VISION.md` and `docs/ROADMAP.md`.

- v0 is review-only. Do not add a path that runs a requester's code.
- A new command or flag goes in `help-json` **and** in `src/guide.src`; a test
  compares them.
- Do not describe a planned feature as if it exists.
- Do not claim that a use is allowed by a vendor's terms, or that it is safe.
- Start programs only through `run` in `src/proc.src`. Never use machin's `exec`
  or `system`: they go through a shell. A test checks this.
- machin's `regex_match` and `regex_groups` take the **string first**, then the
  pattern.
- Treat GitHub text as hostile: `json_valid`, then check every field you read.
- Build with `./build.sh`; test with `python3 -m unittest discover -s tests`.
  Tests never reach GitHub.
- The CLI follows https://cli-specs.intrane.fr/. Check each spec's
  `PROTOCOL.md` before claiming conformance.

## At v0.1

This file becomes the install path: ask the user, install the binary, verify its
hash, run `barnraise install`, run `barnraise doctor`.

## Tracking work

Work is tracked with [beads_rust](https://github.com/Dicklesworthstone/beads_rust)
in `.beads/`: `br ready` for what can start, `br show <id>`, then
`br update <id> --claim` and `br close <id> -r "..."`. The scope of the current
release is `docs/SCOPE-0.1.md`. This repository is public, so issues are too: no
secrets or private infrastructure details.
