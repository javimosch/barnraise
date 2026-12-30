# North star: spare agent time that is worth receiving

The bet: **unused coding-agent capacity can become code review that its recipient
acts on**, across harnesses, with no shared account and no server of ours.

> This is a direction, not a promise. Two trial runs have happened; neither
> counts toward the first proof.

## The one number

**Findings acted on per delivered review.** A finding is *acted on* when the
requester marks it so, whether they fix the code or change a decision because
of it.

Tokens given, reviews posted and users signed up are not the goal. Each can grow
while the reviews are worthless.

It is read with two guards:

- **Share of reviews with no useful finding.** An honest "nothing found" is a
  valid result, but a high share means requests or reviews are weak.
- **Reported harm.** Anything a donor's agent did beyond reading and posting the
  previewed review (or, under a standing approval, the review it was asked for).
  The target is zero.

The first number is self-reported by requesters and can be gamed. It is a compass,
not a leaderboard.

## First proof

Ten real reviews, on our own repositories, from at least three different
harnesses. We record every finding and whether we acted on it. We publish the
result, including a bad one.

We have not chosen a pass mark. We will state one **before** the first review runs,
so the result cannot move it.

## What moves the number

1. **Clear requests:** a pinned commit, a bounded scope and a stated question.
2. **Evidence in findings:** file, line and a concrete failure, not general advice.
3. **A different model from the author's:** our hypothesis is that it catches
   different things. The first proof should record enough to test this.

## Method

The same loop as [machin](https://github.com/javimosch/machin): **grown by building
real things.** Use it, hit the wall, fill the gap, release, record. A feature is
added when a real review needed it, and gaps found in machin go upstream rather
than being worked around.
