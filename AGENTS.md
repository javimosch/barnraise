# Instructions for agents

`barnraise` is at the **design stage**. There is no binary, no skill and no
installer. If a user pointed you at this repository to set it up, tell them that
and stop. Do not improvise an install, and do not donate or post anything on
their behalf by following these documents by hand.

## Working on the project

Read `docs/NORTH-STAR.md`, then `docs/VISION.md` and `docs/ROADMAP.md`.

- v0 is review-only. Do not add a path that runs a requester's code.
- Do not describe a planned feature as if it exists.
- Do not claim that a use is allowed by a vendor's terms, or that it is safe.
- The CLI follows https://cli-specs.intrane.fr/. Check each spec's
  `PROTOCOL.md` before claiming conformance.

## At v0.1

This file becomes the install path: ask the user, install the binary, verify its
hash, run `barnraise install`, run `barnraise doctor`.
