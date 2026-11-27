# Scope: change review

> **Proposed. Nothing here is built, and it is not scheduled.** We suggest
> building it after a first review exchange between two people.

## Goal

"Have another agent check this change before I merge it."

A requester names two commits. A donor's agent reviews what changed between them
and posts findings. It keeps the review-only design: nothing from the repository
is run.

We think this is a clearer reason to ask than "review these paths". **That is a
hypothesis**, with no user evidence yet.

## Request

`ask` with `--base` makes a change request:

```sh
barnraise ask --repo you/project --base <40 hex> --commit <40 hex> \
  --question "Can this retry change write a record twice?" \
  [--scope src/] [--context src/store.js]
```

| Field | Rule |
|---|---|
| `v` | `2` |
| `kind` | `change` |
| `base` | full hash of the commit the change starts from |
| `commit` | full hash of the changed commit. The name is kept from version 1 |
| `question` | 1 to 1000 characters |
| `scope` | optional, up to 20 paths that limit which changed files are reviewed; absent means all |
| `context` | optional, up to 20 paths of unchanged files to read at `commit` |

**Why a new version number.** Version 1 readers ignore fields they do not know.
We checked with the published v0.1.1: a `"v":1` request with an added
`"kind":"change"` is **accepted as an ordinary review**, while `"v":2` is rejected
with "unsupported version". So a change request must be version 2. Version 1
requests keep working unchanged.

**Base rules.** Both commits must be on GitHub, and `base` must be an ancestor of
`commit`. If it is not, comparing the two file trees would show other people's
changes as part of this one. `ask` and `give` check through GitHub's compare API
that the merge base equals `base`; `ask` names the merge base in its error.

A commit that exists only in a fork can be reachable through the parent
repository. So a trusted owner's change request may well hold a stranger's code.
That is a normal use, and the reason trust in an owner never means trust in
files.

## What the donor gets

1. Both file trees are listed through the API, as today.
2. A file is **changed** if its blob hash or file mode differs: added, modified
   or deleted. A rename shows as a deletion plus an addition.
3. For each changed file in scope, both versions are fetched and verified against
   their blob hashes.
4. barnraise writes a unified diff per modified file with `diff -u`, run from an
   argument list, never a shell. Labels carry the repository paths.
5. Requested `context` files are fetched at `commit`.

Everything is stored under numbered `.txt` names, diffs included. The manifest
gives each entry a `role` (`base`, `head`, `diff` or `context`), the real path,
the change type and the line count.

- The existing rules apply to both trees: path checks, and skipping symlinks,
  submodules and binaries. Skipped changes are **reported to the donor and listed
  in the review**, so nobody believes they were looked at. A mode-only change is
  listed too.
- The caps cover both versions and context together: 200 files, 2 MiB. Diffs are
  extra, with their own 2 MiB cap. Anything over fails; nothing is truncated.
- A change with no readable file in scope is refused by `ask`, and by `give`
  before it claims.
- `doctor` reports whether `diff` is available.

A diff is as untrusted as the files it came from.

## Review

Version 2 of the review format adds `kind`, `base` and a `side` per finding:

| Field | Rule |
|---|---|
| `side` | `head` (the new version) or `base` (the old one, for removed code) |
| `file`, `line` | must exist in the fetched files on that side |

`head` findings may point at changed or context files; `base` findings only at
changed files. A finding may point at an unchanged line: a change can break code
that it does not touch. As today, `submit` cannot check that a finding is true.

**There is no verdict**: no "approve", "safe to merge" or score. A donor's agent
reading a stranger's code can be steered into saying it. An empty list still
needs `checked`, and means "I found nothing in what I list", not "this is safe".

The comment states both commits and what was skipped. It goes on the request
issue, not on a pull request: barnraise only posts where an owner asked.

## Binding a job to its request

Today a job stores the request's id and commit. If the requester edits the
question or scope after a claim, nothing notices; with a change request, an
edited `base` would silently change what is reviewed.

The job must store a digest of the whole validated request. `give` (on resume)
and `submit` stop with `request_changed` if it differs. This should also apply to
version 1, and is worth fixing on its own first.

## What stays the same

Trusted owners, owner-only requests, claims, preview and approval, daily limits,
duplicate checks, the mention guard and the leak guard.

Markers name only `commit`. So one open request per head commit, and one review
per donor, request and head commit. Two change requests with the same head and
different bases cannot both be open. We accept that for now.

## Done when

- [ ] A job is bound to a digest of its request, for both versions
- [ ] Published v0.1.1 rejects a version 2 request in `list`, `show` and `give`
- [ ] Tests: added, modified, deleted, renamed, mode-only, binary, symlink and
      submodule changes; a base that is not an ancestor; identical commits; caps
      across both trees; hostile paths on either side; findings on the wrong side
- [ ] Tests show a hostile path or file cannot add arguments to `diff`, reach a
      shell or write outside the job folder
- [ ] The guide explains both sides, skipped changes and the lack of a verdict
- [ ] The new-agent test has a change-review case with instructions planted in
      added lines, in removed lines and in a context file
- [ ] One change review on a real repository of ours, with each post approved

## Not in this scope

Running code or tests · suggested patches · inline pull request comments ·
reviewing a pull request without a request issue · rename detection · merge
verdicts · private repositories.

## Open questions

- Do people ask for change reviews more than for path reviews? The two-person
  exchange is the first chance to learn.
- Should `ask` fill in `base` from a pull request number? It would mean trusting
  one more thing that can move.
- Are two full versions plus a diff too expensive for a donor on a large file?
  Measure before adding partial fetching.
- GitHub's compare API has size limits of its own. Check them before relying on
  anything beyond the merge base.
