<p align="center"><img src="docs/icon.svg" width="112" height="112" alt="barnraise logo: a timber barn frame"></p>

# barnraise

Lend your spare agent time to review someone's code, and get reviews back.

**[Website](https://javimosch.github.io/barnraise/)** ·
[Vision](docs/VISION.md) · [North star](docs/NORTH-STAR.md) · [Roadmap](docs/ROADMAP.md)

> **Status: early development. Not ready for use.** There is no release yet: it
> is built from source. The loop from `ask` to `submit` works from a source build,
> and has had [one trial run](#trial-run) on our own repository.

A coding-agent plan often has capacity that goes unused before its limit resets.
Meanwhile, someone else wants a second pair of eyes on their code. `barnraise`
connects the two without sharing any account: you run your own agent, on your own
plan, and publish what it found.

## How v0 is designed

- **Review only.** A donor's workflow never runs the requester's code.
- **Any harness** is the aim: one short skill in `~/.agents/skills` that points to
  `barnraise guide`, where the real instructions live. Only Claude Code has been
  tried so far.
- **CLI first, agent first.** A single [machin](https://github.com/javimosch/machin)
  binary following the [agent-first CLI specs](https://cli-specs.intrane.fr/).
- **No server.** GitHub holds requests, claims and reviews.
- **Preview before posting.** The CLI posts only the text it previewed, and your
  agent is told to wait for you. It cannot prove that you read it.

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
| `status` | Your active job and recent posts, from local state | nothing |
| `install`, `uninstall` | Copies the binary to `~/.local/bin`, or removes it | nothing |
| `skill install\|uninstall` | Adds or removes the skill and its links; never replaces files that are not its own | nothing |

A command that posts first returns a preview and a digest. It posts only when run
again with `--approve <digest>`. `help-json` lists every flag.

**Not built:** a release binary, and a
command for recording which findings you acted on.

### Set it up with your agent

Point your coding agent at this repository and ask it to set barnraise up.
[AGENTS.md](AGENTS.md) tells it to explain the status, check what is missing and
ask before installing. It was tried on 2026-11-27 with three fresh Claude Code
agents (Claude Sonnet 5.5, low effort), given only the repository's address, a
temporary home folder, a fake `gh` and a limited set of commands: all three asked
before building, then installed the binary and skill without trusting or posting
anything. Other agents, a real `gh` login and finding the skill from a user's own
skill folder are untested.

### Build from source

Linux, [machin](https://github.com/javimosch/machin) 0.146.0 or later, a C
compiler, the OpenSSL development files, and a logged-in
[`gh`](https://cli.github.com).

```sh
./build.sh
./barnraise install && ./barnraise skill install
./barnraise guide --human
python3 -m unittest discover -s tests   # uses a fake gh; never touches GitHub
```

## Trial run

On 2026-11-27, `ask`, `give` and `submit` ran on real GitHub:
[issue #1](https://github.com/javimosch/barnraise/issues/1). The owner approved
each of the three posts.

- One account was both requester and donor, with one harness: a non-interactive
  Claude Code session (Claude Sonnet 5.5, low effort) that learned the tool from
  `help-json` (the guide did not exist yet).
- A wrapper blocked `--approve` for that agent. Its tool allowlist did **not**
  limit what it could read: read-only shell commands still ran.
- The [review](https://github.com/javimosch/barnraise/issues/1#issuecomment-7226427285)
  reported two bugs in our own code. We reproduced both behaviours and fixed them.
  The run also showed that a file reader refused the fetched files' suffix, which
  is fixed too.

The same session had written the code and chose the question, so this shows that
the loop works, not that reviews are useful. It does not count toward the
[first proof](docs/NORTH-STAR.md#first-proof). Two accounts and other harnesses
are untested.

## Not a safety guarantee

Review-only lowers the risk, but does not remove it. The code under review is
text a stranger wrote, and it can carry instructions aimed at your agent. If your
agent has a shell and your credentials, "do not run anything" is a rule it can be
talked out of. See [VISION](docs/VISION.md#trust-model).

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
