# Roadmap

In dogfood order; there are no dates. Ticked items shipped in the v0.1.0
pre-release or have been done since. The v0.1 milestone stays open until its exit
below is met.

## v0.1: one honest loop, on our own repositories

Detailed in [SCOPE-0.1](SCOPE-0.1.md). Tracked with `br`.

- [x] Request format: label, pinned commit, scope, question
- [x] Review format: findings with file, line, evidence and severity
- [x] CLI in machin: `ask`, `list`, `show`, `give`, `submit`, `release`, `status`
- [x] `help-json` and `guide`
- [x] `doctor`
- [x] A trial run on our own repository (not part of the first proof)
- [x] Expiring claims; the earliest comment wins a tie
- [x] Trusted owners only; the request's author must own the repository
- [x] Preview before every post; post only the previewed text
- [x] Donor limits: one active claim, a daily cap, no duplicates
- [x] `install` / `uninstall`, the skill, and links for harnesses that need them
- [x] `AGENTS.md` as the install path
- [x] End-to-end run on real GitHub, and spec conformance
- [x] v0.1.0 pre-release for Linux x86_64
- [ ] Three coding agents chosen, their terms checked, the skill verified in each
- [ ] Pass mark committed, then ten reviews

**Exit:** the [first proof](NORTH-STAR.md#first-proof), with its pass mark written
down beforehand.

## v0.2: ready for strangers

Only if v0.1 reviews were worth reading.

- [ ] Review each supported vendor's terms; drop what we cannot support
- [ ] `feedback`, relay-only (the feedback spec allows this without a server)
- [ ] `update` with content-hash versions
- [ ] Marking findings as acted on
- [ ] Reporting and blocking abusive requests or reviews
- [ ] A private path for security findings
- [ ] Spam handling: anyone can apply a label, so discovery must filter

## v0.3: pulled by use

- [ ] Handoffs: one donor, possibly on another harness, finishes a large review
- [ ] "Review my diff with a different model"
- [ ] Publish the request and review formats as a spec

## Later: writing code

Not scheduled. It requires the whole agent to run in a container or VM, with no
home directory, limited network and no GitHub token, and the CLI outside it
submitting the patch. Without that, it does not ship.

## CLI spec conformance

| Spec | State |
|---|---|
| [output](https://github.com/javimosch/cli-output-spec) | in v0.1.0, with [one known gap](CONFORMANCE.md) |
| [guide](https://github.com/javimosch/cli-guide-spec) | in v0.1.0 |
| [update](https://github.com/javimosch/cli-update-spec): `install` | in v0.1.0 |
| [feedback](https://github.com/javimosch/cli-feedback-spec) | v0.2, relay-only |
| [update](https://github.com/javimosch/cli-update-spec): the rest | v0.2 |
| [telemetry](https://github.com/javimosch/cli-telemetry-spec) | not planned for now |
| [daemon](https://github.com/javimosch/cli-daemon-spec), [trial](https://github.com/javimosch/cli-trial-spec) | no server, so not planned |

## Open questions

- **Where does `/version` live without a server?** The update spec wants a JSON
  response with a JSON content type. Whether static hosting can meet that is
  untested.
- **`update --check` exits 5**, outside the output spec's ranges. Follow the
  update spec, and confirm that is intended.
- **How is "acted on" recorded** with the least effort for the requester?
- **How is a donor's agent and model reported,** given it cannot be verified?
- **Cold start:** who requests reviews after our own repositories?
