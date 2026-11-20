---
description: Write the specification for something not yet built, then stop for human review.
argument-hint: <what to build>
---

Spawn `spec-creator` to write the specification for: **$ARGUMENTS**

Before spawning it, gather what it needs and pass the paths — a subagent starts with
an empty context and sees only your task string:

- the design mockups, if this feature has any (`design-mocks/INDEX.md` — **never**
  open `DevDigest Design (standalone).html`, it is a 1.8 MB base64 bundle)
- the existing specs it must not contradict (`specs/README.md`, and the numbered
  files nearest this feature)
- which packages it spans, so it can name the seams

Then **stop.** Do not plan. Do not build. Do not spawn anything else.

Report, in this order:

1. the path of the spec it wrote
2. its numbered requirements `R1…Rn`, one line each
3. **the assumptions it had to make** — the states the design did not cover, the
   corner cases nobody wrote down, anything it decided rather than found
4. the open questions it could not answer

Item 3 is the reason this command stops here. A spec-creator that guesses silently
produces a plan built on a guess, and by `accept` the guess has become a
requirement nobody agreed to. Read those assumptions before continuing.

Then say, in one line, that the next step is `/ship <spec path>` once the spec reads
right — and that editing the spec is the human's job, not a later agent's: a
revision is a new numbered file, never an edit to this one.
