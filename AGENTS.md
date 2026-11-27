# Instructions for agents

## If your user asked you to set barnraise up

**First tell them this, then ask whether to go on:** barnraise is an early
pre-release, tried only by its author. It lets their agent request and donate code
reviews on public GitHub repositories. Reviewing means reading a stranger's files,
which can try to instruct you.

Setting up must not trust anyone, post anything, or start a review.

1. **Check, without installing anything:** Linux on x86_64 (`uname -sm`), and the
   [`gh`](https://cli.github.com) CLI, logged in (`gh auth status`). The release
   binary also needs glibc 2.34 or later and OpenSSL 3 (`libcrypto.so.3`); if
   either is missing, the program will not start. If something is missing, tell your user. Installing it, or
   logging in, is their decision.
2. **Show your user what you will run and where it writes, and get a yes:** the
   download goes to a new temporary folder; the binary to
   `~/.local/bin/barnraise`; the skill to `~/.agents/skills/barnraise/SKILL.md`,
   plus a link in `~/.claude/skills` if `~/.claude` exists. Folders that are
   missing get created, and any link made is recorded in `~/.barnraise` so it can
   be removed later.
3. **Run each line as its own command**, so your user can read and approve each
   one. Do not chain them or put the URL in a variable. If the folder already
   exists, use another new name.

   ```sh
   mkdir barnraise-v0.1.0
   cd barnraise-v0.1.0
   curl -sSfLO https://github.com/javimosch/barnraise/releases/download/v0.1.0/barnraise-linux-x86_64
   curl -sSfLO https://github.com/javimosch/barnraise/releases/download/v0.1.0/SHA256SUMS
   sha256sum -c SHA256SUMS
   ```

   **Stop if the check does not say OK.** It shows the download is intact; it does
   not independently prove who built it. Then:

   ```sh
   chmod +x barnraise-linux-x86_64
   ./barnraise-linux-x86_64 install
   ~/.local/bin/barnraise skill install
   ```

   If your harness reads skills from another folder, add `--link <that folder>`
   to `skill install`. Do not guess the folder.

   **To build from source instead** (if your user prefers it): you need a C
   compiler (`cc --version`), the OpenSSL development files (this fails without
   them: `echo '#include <openssl/evp.h>' | cc -E -x c - >/dev/null`) and
   [machin](https://github.com/javimosch/machin) 0.146.0 or later
   (`machin guide` reports the version). In a clone of this repository run
   `./build.sh`, `./barnraise install`, then `./barnraise skill install`.
4. Read the result: report anything under `skipped`, and a note that the folder
   is not on `PATH` (do not edit their shell profile unasked).
5. Run `~/.local/bin/barnraise doctor` and `~/.local/bin/barnraise guide`. Tell
   your user what `doctor` found, including its isolation result and what it
   cannot tell. If `ready` is false, say what failed. Then stop.

To remove it: `barnraise skill uninstall` (check `not_removed`), then
`barnraise uninstall`. The trust list and records in `~/.barnraise` stay.

Do not donate or ask for a review by following this file. That follows
`barnraise guide`, and only when your user asks.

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
