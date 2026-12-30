# Scope: v0.1, one honest loop

> v0.1.0 is released as a pre-release. The milestone stays open until every box
> below is ticked. `br` in `.beads/` shows what is built.

## Goal

Run the [first proof](NORTH-STAR.md#first-proof): ten real reviews of our own
repositories, from at least three coding agents, with the pass mark written down
before the first one.

Anything the proof does not need is out.

## Boundary: trusted owners only

The donor configures a list of GitHub users whose requests they accept. It starts
empty. `list` and `give` ignore everyone else.

- A request counts only if the issue's author is that user and the repository's
  owner. Organisation repositories are out.
- This puts spam filtering, reporting and blocking outside v0.1. It does **not**
  make fetched content safe: a trusted owner's repository can contain other
  people's text.

## Commands

All print JSON by default and follow the output spec.

| Command | Does | Posts to GitHub |
|---|---|---|
| `doctor` | Checks `gh`, its login, local state, the installed binary and skill links; reports build requirements; lists signs of exposure. Verdict `exposed` or `unknown`, never "isolated". Exits 0 whenever it could run; `ready` says the result | no |
| `trust add\|rm\|ls` | Edits the trusted-owner list | no |
| `ask` | Builds a request from `--repo`, `--commit`, `--scope`, `--question` and an optional `--title`; checks the commit and scope on GitHub | an issue, after approval |
| `list`, `show` | Reads open requests from trusted owners | no |
| `give <id>` | Claims a request and fetches its files; run again, it resumes | a claim comment, after approval |
| `submit <id> --file review.json` | Validates and previews the review, then posts it and deletes the job | a review comment, after approval |
| `release <id>` | Drops the claim and deletes the job | a release comment, after approval, only while the claim holds |
| `status` | Shows the active job and the last 24 hours of posts, from local state | no |
| `guide`, `help-json`, `version` | Self-description | no |
| `install`, `uninstall` | The binary only, as the update spec requires | no |
| `skill install\|uninstall` | The skill in `~/.agents/skills`, a link for Claude Code, and `--link <folder>` for other harnesses; replaces and removes only its own; separate from `install` | no |

`<id>` is `owner/repo#number`.

## Formats

**Request:** a public issue labelled `barnraise`. Its body holds one fenced block
tagged `barnraise-request`, containing JSON:

| Field | Rule |
|---|---|
| `v` | `1` |
| `commit` | full 40-character hash |
| `scope` | 1 to 20 relative paths |
| `question` | 1 to 1000 characters |

**Review:** one comment holding readable text and one `barnraise-review` JSON block:
`v`, `commit`, `agent` and `model` (self-reported), and `findings`, each with
`file`, `line`, `severity` (`high`, `medium`, `low`), `problem` and `evidence`.
An empty list is valid and needs a note of what was checked. Only these fields are
published, never the review file itself, and free text goes inside code blocks.
`submit` checks that
each file and line exist in the fetched files. It cannot check that a finding is
true.

Unknown versions are rejected.

## Posting

1. A command that posts first returns the exact text and a digest of that text,
   the target and the action. Nothing is posted.
2. Running it again with `--approve <digest>` posts, only if the digest still
   matches.

This guarantees that **what is posted is what was previewed**. It does not prove
that a person read it: an agent can run both steps. The skill tells the agent to
show the preview and wait. All public wording must keep that distinction.

- One active job per donor.
- Requests, claims and reviews are each capped at 3 per rolling 24 hours. Claims
  are capped too, or claim and release could be repeated without end.
- A donor claims and releases a given request once.
- No second review of the same request and commit.
- Duplicates are checked in local state and in the comments on GitHub. If the
  list is too long to read completely, nothing is posted.
- A post whose outcome is unknown (a timeout) counts toward the cap. Running the
  same approval again adopts it if GitHub has it, and posts it if not.
- **No `@mentions` outside code**, so a manipulated review cannot notify people
  from the donor's account. Where telling code from text is not certain, the post
  is refused: code blocks must start at the left margin, inline code uses single
  backticks paired on one line, and `<` is not allowed outside code. This was
  spot-checked against GitHub's renderer, which is evidence and not proof.
- The CLI posts only through `gh`.
- Limits live in local state and on what the CLI can read from GitHub. A donor
  can get around them by not using the CLI.

- **Possible leaks are refused:** common token formats, private keys and paths
  under the donor's home folder. A review is written by an agent that read a
  stranger's files, so it could be steered into quoting yours. This is a net for
  accidents and crude attempts, **not a secret scanner**: anything reworded,
  encoded or split gets through. Reading the preview is still what protects you.

Since v0.1.3 a donor can opt out of step 1 for named repositories of trusted
owners, for at most 7 days: `ask`, `give` and `submit` with `--standing` post
without a preview. Every other rule in this section still applies. See
[standing approval](../README.md#standing-approval-opt-in).

## Claims

A claim is a comment that lasts 4 hours, counted from the time GitHub records for
it. The text holds no timestamp, so the preview does not change between the two
calls. Who holds a request is worked out from its comments alone, oldest first:

- A claim counts only if nobody held the request when it was made. A claim that
  lost a race stays void after the winner lets go, with no further post.
- Only an account's first claim counts, so claiming again cannot extend a hold.
- **A comment counts as what it said when posted.** Editing or rewording a claim
  does not undo it, and editing an old remark into a claim does not make one. The
  first text comes from GitHub's edit history, read only when a comment was
  edited. If it cannot be read, the command fails. If the author deleted that old
  version, a claim grants nothing but still used up the account's one claim.
- **A deleted comment leaves no trace**, so deleting a claim does undo it: the
  account can claim again, and a claim that lost to it can take over.
- The holder's release or review ends the claim.

A job is bound to a digest of the whole request as claimed (since v0.1.2). If the
requester edits the question, scope or commit, `give` and `submit` stop with
`request_changed`; `release` still works. Formatting and text outside the request
block do not count.

`give` fetches nothing until the comments show that its claim holds. Run again on
your own active job, it posts nothing and fetches what is missing. `release`
posts only while your claim holds. If it expired, or the request is closed, gone
or no longer trusted, the job is dropped without posting. A GitHub failure that
may be temporary stops instead.

Expiry is compared with the donor's clock. A claim does not reserve anything: it
asks others using barnraise not to duplicate work. Several accounts could still
take turns holding a request.

## Fetching files

- Read the tree and blobs at the pinned commit through the GitHub API. No
  `git clone`, no archive extraction.
- Regular files in scope only. Skip symlinks and submodules, and report them.
- Reject absolute paths, `..`, `.git` and control characters.
- Cap the file count and total size; fail rather than truncate.
- Write files without execute permission.
- Skip binary files, and report them.
- Check every file against its git blob hash. Write nothing unless all pass.
- Caps: 200 files, 1 MiB per file, 2 MiB in total.
- **No repository name reaches the disk:** files are stored as
  `files/0001.txt` and so on, and `manifest.json` maps each to its real path.

Coding agents load files such as `AGENTS.md`, `CLAUDE.md` or `.claude/`
automatically. Numbered names need no list of risky names, and also rule out path
traversal and collisions. This lowers the risk. It does not stop an agent from
following text that it reads.

## Running `gh` safely (first task)

machin 0.146.3's `exec` and `system` take a shell command string. `barnraise`
passes values that strangers control, so **a shell string is not acceptable**.

**Decided:** a small C shim, [`src/proc.h`](../src/proc.h), calling `execvp`, as
[sealed](https://github.com/javimosch/sealed) does. It keeps v0.1 independent of
a compiler release. An argument-list builtin upstream in machin is still wanted.
Every identifier is validated before use, and comment bodies go through standard
input.

Remote text also needs real JSON checks: machin's `parse` does not report errors,
so check `json_valid` and then every field.

## Build and install

Linux x86_64 only. One binary attached to a GitHub release with its SHA-256, and
a build script for people who prefer source. Requires an authenticated `gh`.
`AGENTS.md` becomes the install path and asks the user first.

## Measuring

For v0.1, "acted on" is recorded by hand in `docs/proof/`: one entry per review
with the agent, model, findings, a verdict for each, and any harm observed. No
command for it until v0.2.

## Done when

- [x] `ask` to `submit` works end to end on a real public repository of ours
- [x] Tests show hostile input cannot reach a shell, write outside the job
      folder, or keep an auto-loaded file name
- [x] Tests cover a lost claim, an expired claim, a changed preview, the daily
      cap and a duplicate review
- [x] Output and guide conformance is checked against each spec's `PROTOCOL.md`
      ([results](CONFORMANCE.md))
- [ ] The skill works from a fresh session in three coding agents
- [ ] The pass mark is committed before the first proof review
- [ ] Ten reviews are recorded and the result is published
- [ ] The site, README and blog still match what was built

## Not in v0.1

Running or writing code · strangers' repositories · organisation repositories ·
private repositories · handoffs · `update`, `feedback`, telemetry · token
accounting · a command for verdicts · macOS and Windows · a server.

Vendor terms are reviewed in v0.2, **before** anyone else is invited. In v0.1 we
only donate to ourselves. That does not settle whether each agent's terms allow
this use, so check them for the three used in the proof.
