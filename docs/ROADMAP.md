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
- [x] Opt-in standing approval for unattended posting, per repository, expiring (v0.1.3)
- [ ] Three coding agents chosen, their terms checked, the skill verified in each
- [ ] Pass mark committed, then ten reviews

**Exit:** the [first proof](NORTH-STAR.md#first-proof), with its pass mark written
down beforehand.

## v0.2: ready for strangers

Only if v0.1 reviews were worth reading.

- [ ] Contained read-only donating ([isolation, stage 1](#isolation))
- [x] Bind a job to a digest of its whole request, not only its commit (v0.1.2)
- [ ] Review each supported vendor's terms; drop what we cannot support
- [ ] `feedback`, relay-only (the feedback spec allows this without a server)
- [ ] `update` with content-hash versions
- [ ] Marking findings as acted on
- [ ] Reporting and blocking abusive requests or reviews
- [ ] A private path for security findings
- [ ] Spam handling: anyone can apply a label, so discovery must filter

## v0.3: pulled by use

- [ ] Handoffs: one donor, possibly on another harness, finishes a large review
- [ ] "Review my diff with a different model": [change review](SCOPE-change-review.md)
      (proposed; it may move earlier if testers ask for it)
- [ ] Publish the request and review formats as a spec

## Isolation

**Today there is none that barnraise provides.** The agent, `barnraise` and the
`gh` login run in the same place. `doctor` reports signs of exposure and never
claims isolation.

Putting all of that in one container would protect the donor's other files, but
would not be enough:

- **The agent needs access to its model.** That credential is inside. If a
  stranger's code ran there too, it could try to take or use it.
- **The agent can reach the GitHub login directly.** It can call `gh`, or read
  its token, without going through barnraise, so previews and limits do not bind
  it.

So the aim is three separate parts:

| Part | Holds | Does | Must not |
|---|---|---|---|
| **Broker** (`barnraise`) | the GitHub login, trust list, limits, job state | all GitHub access; fetching; checking; posting; asking the person to approve | run the requester's code |
| **Agent** | access to its model only | reads the job files; writes findings; asks the broker through a narrow interface | hold a GitHub token or other keys; run the requester's code; reach hosts other than its model |
| **Test sandbox** (only for running code) | nothing secret | runs the code, with limits on time, memory and disk; thrown away after each job | have credentials or network access, or reach the agent or broker except by returning bounded output |

The broker takes approval from the person through a channel the agent cannot
write to. That would let barnraise know that **someone answered**, which a digest
alone cannot. It still would not prove they read the text.

Through the broker, the agent gets only job operations: no trust changes, no
arbitrary GitHub calls, and no way to approve.

### Stage 1: contained read-only donating

Broker and agent separated; no test sandbox, because nothing runs. A setup a
donor can start with one command, on one coding agent first.

**Ships only when tests show** that from inside the agent's environment: the
GitHub token and the donor's files cannot be read; other hosts cannot be reached;
and a post, a trust change or an approval cannot be made around the broker.

Build it only after real donors tell us setup is what stops them, or before we
ask anyone to review a stranger's code, whichever comes first.

### Stage 2: running code

Not scheduled. Considered only if two or more people find read-only exchanges
worth repeating.

- The agent sends a patch and a command to the test sandbox. Neither the agent
  nor the broker runs them.
- Dependencies are prepared beforehand, in a separate step that has no
  credentials. Installing packages can run code, so it is as untrusted as the
  tests, and its network access is limited to the package sources.
- The broker checks any patch and shows it before posting. The requester treats
  it as untrusted code.
- **Ships only when tests show** that code in the sandbox cannot reach the
  network, any credential, the agent or the broker.

Without this separation, writing and running code does not ship.

### What remains even then

- An injected agent can still put anything it can read into the model requests
  it is allowed to make, or into a review that a person then approves.
- Its model access can be misused within the limits of that access.
- Test output is text from a stranger and can try to steer the agent.
- A container shares the host's kernel and can be escaped. A virtual machine is a
  stronger boundary.

### Open questions, not yet checked

- Can a coding agent be limited to its model's hosts and still work, and does its
  vendor allow running it this way?
- Can the model credential be kept outside the agent's environment, behind a
  proxy, for each agent? Do the vendor's terms allow that?
- What is the narrowest GitHub token that can comment on **another person's**
  public repository? If it also grants writes to the donor's own repositories,
  keeping it in the broker matters even more.
- Which container or VM tool can a donor reasonably be asked to install?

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
