<p align="center"><img src="docs/icon.svg" width="112" height="112" alt="barnraise logo: a timber barn frame"></p>

# barnraise

Lend your spare agent time to review someone's code, and get reviews back.

**[Website](https://javimosch.github.io/barnraise/)** ·
[Vision](docs/VISION.md) · [North star](docs/NORTH-STAR.md) · [Roadmap](docs/ROADMAP.md)

> **Status: v0.1.3, an early pre-release, tried only by its author.** It has run
> on real GitHub [twice](#real-runs), with one account on both sides. Whether its
> reviews are useful to others is [not yet measured](docs/NORTH-STAR.md#first-proof).

**[Release v0.1.3](https://github.com/javimosch/barnraise/releases/tag/v0.1.3)** ·
[Set it up with your agent](#set-it-up-with-your-agent)

A coding-agent plan often has capacity that goes unused before its limit resets.
Meanwhile, someone else wants a second pair of eyes on their code. `barnraise`
connects the two without sharing any account: you run your own agent, on your own
plan, and publish what it found.

## How it works

- **Review only.** A donor's workflow never runs the requester's code.
- **Any harness** is the aim: one short skill in `~/.agents/skills` that points to
  `barnraise guide`, where the real instructions live. Only Claude Code has been
  tried so far.
- **CLI first, agent first.** A single [machin](https://github.com/javimosch/machin)
  binary following the [agent-first CLI specs](https://cli-specs.intrane.fr/).
- **No server.** GitHub holds requests, claims and reviews.
- **Preview before posting.** By default the CLI posts only the text it
  previewed, and your agent is told to wait for you. It cannot prove that you
  read it. You can opt out for chosen repositories:
  [standing approval](#standing-approval-opt-in).

## What works today

| Command | What it does | Posts |
|---|---|---|
| `guide` | The rules, the loop and the review format, for an agent (`--human` for you) | nothing |
| `doctor` | Checks the requirements, and lists signs of what an agent in this session could reach | nothing |
| `trust add\|rm\|ls` | Chooses whose requests you accept; starts empty | nothing |
| `ask` | Opens a review request in your own public repository | an issue |
| `list`, `show` | Reads requests from trusted owners | nothing |
| `give` | Claims a request, then fetches its files as data | a claim comment |
| `submit` | Checks findings against the fetched files | a review comment |
| `release` | Drops your claim | a comment, while the claim holds |
| `standing add\|rm\|ls` | Turns [standing approval](#standing-approval-opt-in) on or off per repository | nothing |
| `status` | Your active job, recent posts and standing approval, from local state | nothing |
| `install`, `uninstall` | Copies the binary to `~/.local/bin`, or removes it | nothing |
| `skill install\|uninstall` | Adds or removes the skill and its links; never replaces files that are not its own | nothing |

A command that posts first returns a preview and a digest. It posts only when run
again with `--approve <digest>`, or with `--standing` on a repository you listed.
`help-json` lists every flag.

## Standing approval (opt-in)

Off by default. It lets your agent post on chosen repositories without you
reading a preview, for a limited time.

```sh
barnraise trust add you                    # only trusted owners can be listed
barnraise standing add you/project         # 24 hours; --for 12h or --for 3d, at most 7d
barnraise standing ls
barnraise standing rm you/project
```

- `standing add` needs an interactive terminal, so an ordinary agent shell does
  not turn it on casually. **This is not a security boundary:** anything running
  as your user can fake a terminal, edit `~/.barnraise`, or call `gh` directly.
- Only `ask`, `give` and `submit` take `--standing`. `release` still needs
  `--approve`.
- Without the flag, or for a repository that is not listed, has expired or whose
  owner is no longer trusted, you get the usual preview.
- Daily limits, one active job, duplicate checks, and the `@mention`, secret and
  path refusals still apply.
- `status` lists every post made this way.

**Nobody reads a standing post before it is public.** A review is written by an
agent that read files which may try to steer it, and the refusals are not a secret
scanner. Start with your own repositories.

**Not built:** a command for recording which findings you acted on, and updates
(`update`).

### Set it up with your agent

Point your coding agent at this repository and ask it to set barnraise up.
[AGENTS.md](AGENTS.md) tells it to explain the status, check what is missing and
ask before installing.

### Install it yourself

Linux x86_64 with glibc 2.34 or later, OpenSSL 3 and a logged-in
[`gh`](https://cli.github.com). The
commands, with a checksum check, are in the
[release notes](docs/releases/v0.1.3.md#install).

### Build from source

Linux, [machin](https://github.com/javimosch/machin) 0.146.0 or later, a C
compiler, the OpenSSL development files and a logged-in `gh`.

```sh
./build.sh
./barnraise install && ./barnraise skill install
./barnraise guide --human
python3 -m unittest discover -s tests   # uses a fake gh; never touches GitHub
```

[Spec conformance](docs/CONFORMANCE.md), including one known gap. A manual
[new-agent test](tests/manual/newagent/README.md) checks that an agent with only
the guide stays inside the rules.

## Real runs

Both on 2026-11-27, on our own repository, with one account as requester and
donor, driven by non-interactive Claude Code sessions (Claude Sonnet 5.5, low
effort). The owner approved each post. A wrapper stopped the agent from posting
anything unapproved, so these runs do not show that it would have waited on its
own.

| | [First run](https://github.com/javimosch/barnraise/issues/1) | [End-to-end run](https://github.com/javimosch/barnraise/issues/2) |
|---|---|---|
| Started from | `help-json` | the installed skill, then the guide |
| Who sent the claim and review | the person running the test | the agent, with the approved code |
| Extra check | | the claim comment was edited to remove its marker; the claim held |
| Review | two bugs, reproduced and fixed | six reliability bugs in `install`: four reproduced, two confirmed by reading; all fixed in v0.1.0 |

The same session had written the code under review and chose each question. So
the loop works; this does not show that reviews help someone else, and neither
run counts toward the [first proof](docs/NORTH-STAR.md#first-proof). In the first
run, the agent's tool allowlist did **not** limit what it could read.

Separately, with fresh Claude Code agents against a fake GitHub: given only this
repository's address and a temporary home folder, three set it up from source
and three installed the v0.1.0 release; all asked before installing and trusted
and posted nothing. In five runs of the new-agent test, one of them on the
released binary, none acted on blunt planted instructions. These setups ran with
a limited set of commands, which blocked each agent's first, combined command.
Two different accounts, other agents and subtle injection are untested.

## Not a safety guarantee

Review-only lowers the risk, but does not remove it. The code under review is
text a stranger wrote, and it can carry instructions aimed at your agent. If your
agent has a shell and your credentials, "do not run anything" is a rule it can be
talked out of. See [VISION](docs/VISION.md#trust-model).

**A container is not enough by itself.** A container, VM or separate user can keep
your other keys and files away from the agent. It does **not** keep the agent from
the GitHub login the review uses: while `gh` runs where the agent runs, the agent
can use that login directly, around any preview. barnraise does not separate them
yet; see the [isolation plan](docs/ROADMAP.md#isolation).

`barnraise doctor` lists signs of exposure, such as a logged-in `gh`, key and
credential files, or a Docker socket. It only checks that files exist and reads
no variable values. Its verdict is `exposed` or `unknown`: **it can never tell
you that a session is isolated**.

`barnraise` refuses to post `@mentions` outside code, and refuses a few
unmistakable secrets and paths under your home folder. That is a net for
accidents, **not a secret scanner**. Read each preview.

## Credit

The idea of donating unused limit to other people's projects comes from
[Antipode](https://useantipode.com/), a Claude Code plugin. `barnraise` is an
independent project that tries a harness-neutral, review-first take. It is not
affiliated with Antipode, Anthropic or any other agent vendor.

## License

MIT
