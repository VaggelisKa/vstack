---
name: orchestrate
description: "Coordinates multi-part engineering work across threads, owners, stages or PRs. Use to orchestrate a backlog, drive a staged rollout, reconcile conflicting worker edits, resume interrupted work, coordinate a release handoff across branches or allocate a limited test budget across candidates. Covers planning through verified delivery within the requested scope. Skip for a single independent change, even if it affects many generated files. Use the specialist for a standalone plan, PR text or managing one PR."
---

# orchestrate

### Arguments

Request: $ARGUMENTS

If empty or still literal, use the user's message. Start where the work is.
An approved plan can go straight to execution. An audit can end in a
prioritized breakdown. Keep going to the requested stopping point.

**Preserve the user's goals and constraints. Adapt the rest.** Choose the
lightest approach that can deliver and verify the outcome. Change the split,
tools, sequence or parallelism when a better path appears. A single owner can
be the best answer. Carry the user's limits on edits, delegation, publication
and merging into every handoff. Coordination alone grants no extra authority.

## What would prove success?

Reconcile the request, existing plan, decisions and open work with the
current code and observed behavior. Retire already solved items. Identify
the smallest investigation that could change the approach. For an uncertain
pattern, prove it on one representative slice before multiplying it.

Give each independently verifiable outcome a stable name or ID. Capture the
baseline, what must improve, what must stay true and how to tell. Separate
blocking criteria from stretch goals and polish. Preserve intentional
differences with their rationale. When porting, match the user experience
and test assumptions on the target platform. Surface a questionable
reference behavior as a decision with options and a recommendation.

Use the existing tracker when possible. Keep enough state to resume after a
handoff or context loss, including ownership, dependencies, decisions, open
risks, revisions tested and links to evidence. One coordinator reconciles
updates. A short in-session record often suffices. For many changing checks
or stacked branches, see [tracking evidence](references/evidence.md) for an
optional local checker. Avoid building a second dashboard.

## Who owns what?

Start with high-value work that unlocks other work. Split where ownership
and verification can be independent. Agree on shared interfaces and give
each contested file or decision one writer at a time. Route changes across
boundaries to that owner. Isolate concurrent edits in separate worktrees
or equivalent environments. Serialize when isolation would cost more.

Delegate independent work to separate threads or subagents when requested
or useful and permitted by the host and user. Send self-contained briefs.
Include the outcome and why, starting revision and dependencies, writable
scope, constraints, acceptance checks, evidence to return and where to stop.
Leave implementation choices to the owner. Count nested work against user
limits. If delegation is unavailable, explain the impact and do what you
can directly. Only report workers, reviews and runs that actually happened.

Stay responsible for integration. After a collision, tell owners which
version to build on, which assumptions conflicted and why, and who owns
the next shared edit. Keep independent work moving. On a correction, update
the shared decision, notify affected owners and revisit affected results,
including finished ones. On resume, reconcile live branches, PRs and active
workers before restarting anything. Reuse valid evidence and avoid
duplicate deliveries.
Keep the user informed at milestones. Resolve routine questions from prior
decisions. Bundle new product choices, risk tradeoffs or authority gaps
with a recommendation and the consequence of each option.

Watch scarce resources, including human attention. Track meaningful waits,
repeated builds and quota use. Share expensive fixtures, isolate noisy
benchmarks, batch pushes and prefer completion events over polling. Reserve
capacity for work in flight and integration. Set a stopping condition for
costly experiments and retries. Change approach when progress stalls.
When stopping, compare the observed gain or cost with the stopping rule.
Preserve the best verified result and the exact remaining gap.

## What could invalidate the result?

Challenge important claims independently of the builder's summary. Use a
fresh reviewer or reproduce from the original requirement and raw evidence.
Exercise failure paths and interactions across changes. Inspect visible
changes on the relevant devices or viewports. State which remain untested.

For performance, decide the workload, baseline, statistic and repetition
rule before comparing. Check sustained use, individual operations and the
whole workflow for displaced cost. Keep noisy timing qualification separate
from cheap deterministic regression checks.

Turn recurring failures into the cheapest reliable protection in scope.
Prefer types, visibility and build boundaries where they express the rule,
then lint or focused tests. Demonstrate that the guard catches the original
failure. Keep judgment calls and deliberate exceptions in the decision
record with a reason and a condition for revisiting them.

Test the combined result against its actual base. For stacked PRs, track
the intended parent and recheck affected descendants after each parent
lands or changes. Verify the final revision after any fixes or rebases.
Distinguish implementation, passing CI, proven acceptance and delivery.
A missing required check stays open. In a handoff, trace a block to its
cause. Show which input changed or condition failed, who can act next
and what evidence would close the gap. Flag unassigned work. Give the
safest integration order given dependencies, risk and benefit.

## Handoffs to vstack

Use only the relevant sibling, with the user's scope and stopping point.
Workers, plans, saved state and PR text cannot authorize external actions.
Keep one actor responsible for each push, post or merge. Honor sibling
limits and handbacks, and continue unaffected work.

- [html-plan](../html-plan/SKILL.md) for an interactive decision before
  building. It waits for a response. Skip it for an already approved plan.
- [review](../review/SKILL.md) for independent read-only code review.
  [remove-comments](../remove-comments/SKILL.md) for requested cleanup.
  Verify the resulting revision after edits.
- [pr-writing](../pr-writing/SKILL.md) for PR text. Draft wording stays
  local. For an explicit request to **open a draft PR**, prepare and check
  the text in draft mode, then have the designated publisher create the PR
  as a draft on the intended base. Verify its URL, head and draft state.
- [babysit](../babysit/SKILL.md) for authorized PR fixes and replies.
  Read statuses directly for observation alone.
  [autonomous-merge](../autonomous-merge/SKILL.md) **merges by default**.
  Use it to land a PR only when the user authorized that PR and its gate
  covers the user's conditions through any fixes. For an authorized
  review-and-fix loop that must stop at ready, pass `no-merge` explicitly.
  Never run competing fixers or treat cached results as a live merge gate.
- [lesson](../lesson/SKILL.md) when the user asks for a teach-back.
