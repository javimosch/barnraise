# Vision

> This is the intent. The [README](../README.md#what-works-today) says what is
> built. v0.1.3 is an early pre-release.

A barn raising is neighbours spending a day on one person's barn, knowing the
favour goes around. `barnraise` is that for software, with agent time.

## What you share

You do **not** share a subscription, a token or a quota. You run your own agent
and publish its work. That is also why the design can be harness-neutral: the
protocol cares about the review, not about which agent wrote it.

## The shape

| Piece | Job |
|---|---|
| **Skill** (`~/.agents/skills/barnraise/SKILL.md`) | Short on purpose: run `barnraise guide` and follow it |
| **CLI** (one machin binary) | Everything that must be predictable: listing, claiming, fetching, checking, limits, posting |
| **Agent** (yours) | The thinking |
| **GitHub** | The only backend |

Some harnesses do not read `~/.agents/skills`. `skill install` links the skill for
Claude Code, and `--link <folder>` covers others. Only Claude Code has been tried.

## How a review flows

1. A repository owner runs `ask`. It opens an issue in **their own** public
   repository, labelled `barnraise`, with a pinned commit, a scope and a question.
2. A donor runs `list`, then `give <id>`. The CLI posts a claim that expires, and
   fetches the files at that commit as data. It runs nothing from them: no hooks,
   no build, no install.
3. The donor's agent reads and writes findings in a fixed format.
4. `submit` checks the format and returns the exact text as a preview. The
   agent is told to wait for the donor. A second, approving call posts **one
   review comment** on the request.
5. The requester marks which findings they acted on (by hand for now).

## Principles

- **Review only, first.** Writing and running code waits for real isolation, with
  the code kept apart from the agent and every credential.
- **Agent first, CLI first.** JSON on stdout, typed errors, semantic exit codes,
  an embedded guide.
- **Opt-in only.** Only a repository's owner can ask for its review. For
  organisation repositories we have to define who counts. No unsolicited reviews.
- **A person should decide.** The skill tells the agent to donate only when a
  person asks, and to wait after each preview. The CLI posts only previewed text,
  but cannot prove that a person started a donation or read a preview.
- **Unattended is opt-in only.** Off by default. A donor can give a
  [standing approval](../README.md#standing-approval-opt-in) for named
  repositories of trusted owners, for at most 7 days, starting with their own.
  Turning it on needs a terminal, which is a speed bump, not a security boundary.
- **Protect the donor's account.** One active claim, a daily cap, no repeated
  comments.
- **No invented accounting.** Harnesses do not report usage the same way. Token
  counts are optional and self-reported. No points, no money.
- **No credentials.** The CLI never proxies or pools model access.

## Trust model

**The donor is exposed to the request.** The issue text and the code are written
by a stranger and can contain prompt injection. The CLI can control what it does
itself. It cannot restrict an agent that has its own shell, files and
credentials.

So review-only means the *workflow* never runs the code. It does not mean the
code *cannot* cause anything to run. We will:

- present fetched content as untrusted data;
- have `doctor` report what it can detect about isolation, and say when it
  cannot tell;
- recommend donating from a container or a separate user without your keys. That
  protects your other files, **not the GitHub login the review itself uses**:
  today the agent can reach it directly, around any preview. Keeping it out of
  reach needs the [separated design](ROADMAP.md#isolation), which is not built;
- treat the preview as a check on what the CLI posts, not as containment. Under
  a standing approval even that check is skipped.

**The requester is exposed to the review.** It can be wrong, made up or hostile.
It is advice. Do not paste its commands into a shell, or hand it to an agent as
instructions.

**Everyone sees everything.** barnraise uses public repositories and public comments. Do
not request review of secrets or private code. A possible security hole should
not be posted in public; there is no private channel yet, so the reviewer should
tell the requester only that they need one, without details.

## Vendor terms

Not sharing accounts does not by itself make this allowed. **We have not reviewed
any vendor's terms.** That review comes before a public release, per harness, and
donors remain responsible for the terms of their own plan.

## Non-goals

Selling or trading quota. Account or key sharing. A hosted marketplace.
Autonomous agents posting on strangers' repositories. Replacing human review.
