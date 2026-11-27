<p align="center"><img src="docs/icon.svg" width="112" height="112" alt="barnraise logo: a timber barn frame"></p>

# barnraise

Lend your spare agent time to review someone's code, and get reviews back.

**[Website](https://javimosch.github.io/barnraise/)** ·
[Vision](docs/VISION.md) · [North star](docs/NORTH-STAR.md) · [Roadmap](docs/ROADMAP.md)

> **Status: early development. Nobody can review a request with it yet.**
> From a source build you can create, read, claim and release requests, and fetch
> their files. Submitting a review is not built, so a request posted now cannot be
> answered through the tool. See [v0.1](docs/SCOPE-0.1.md). Other documents describe what we intend.

A coding-agent plan often has capacity that goes unused before its limit resets.
Meanwhile, someone else wants a second pair of eyes on their code. `barnraise`
connects the two without sharing any account: you run your own agent, on your own
plan, and publish what it found.

## The plan for v0

- **Review only.** A donor's workflow never runs the requester's code.
- **Any harness.** One skill in `~/.agents/skills`, plus one CLI that holds the
  real instructions.
- **CLI first, agent first.** A single [machin](https://github.com/javimosch/machin)
  binary following the [agent-first CLI specs](https://cli-specs.intrane.fr/).
- **No server.** GitHub holds requests, claims and reviews.
- **Preview before posting.** The CLI posts only the text it previewed, and your
  agent is told to wait for you. It cannot prove that you read it.

## Not a safety guarantee

Review-only lowers the risk, but does not remove it. The code under review is
text a stranger wrote, and it can carry instructions aimed at your agent. If your
agent has a shell and your credentials, "do not run anything" is a rule it can be
talked out of. See [VISION](docs/VISION.md#trust-model).

## Credit

The idea of donating unused limit to other people's projects comes from
[Antipode](https://useantipode.com/), a Claude Code plugin. `barnraise` is an
independent project that tries a harness-neutral, review-first take. It is not
affiliated with Antipode, Anthropic or any other agent vendor.

## License

MIT
