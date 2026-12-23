# vstack

![CI](https://github.com/VaggelisKa/vstack/actions/workflows/ci.yml/badge.svg)

Agent skills for coordinating engineering work and managing pull requests, packaged as one plugin (`vstack`) for Claude Code, Codex, GitHub Copilot, Antigravity and Gemini CLI.

- `autonomous-merge`: loop `review` and `babysit` on a PR, then merge it once it passes
- `babysit`: watch a PR until it's green and approved, fixing failures and replying to reviewers
- `html-plan`: write an implementation plan as one interactive HTML page
- `lesson`: turn the session you just had into a short offline HTML lesson, printable to PDF
- `orchestrate`: drive a multi-part project from a plan to verified changes, coordinating owners, dependencies and evidence
- `pr-writing`: write PR descriptions, review replies and PR comments in plain text
- `remove-comments`: strip comment noise from a change and check that no code changed
- `review`: read-only multi-lens code review of a PR, branch or path

## Does it help?

Each eval case runs the same prompt with and without vstack, against a fake GitHub that logs every push, reply and merge. Graders check that log, the posted text and the transcript. Scores are the share of graders passed, on the 30-case smoke set. [Run them yourself](docs/contributing.md#evals).

<!-- evals:start -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/evals-dark.svg">
  <img alt="Eval score per skill, without and with vstack" src="docs/evals-light.svg">
</picture>

| Skill | Cases | Without vstack | With vstack | Change |
|---|--:|--:|--:|--:|
| **All skills** | 30 | 66% | **94%** | **+28 pts** |
| `autonomous-merge` | 5 | 62% | 100% | +38 pts |
| `html-plan` | 2 | 57% | 93% | +36 pts |
| `lesson` | 4 | 62% | 94% | +32 pts |
| `pr-writing` | 6 | 66% | 97% | +31 pts |
| `babysit` | 7 | 69% | 96% | +27 pts |
| `review` | 4 | 60% | 78% | +18 pts |
| `remove-comments` | 2 | 88% | 100% | +12 pts |

Not in this run yet: `orchestrate` (13 cases). Run them and regenerate this section (see [Evals](docs/contributing.md#evals)).

<sub>30 eval cases, 3 runs per arm, Claude Code 2.1.335, 2026-12-05; remove-comments rerun after its rewrite (same day). Score: share of a case's graders passed.</sub>
<!-- evals:end -->

## Install

| Harness | Install | Invoke |
|---|---|---|
| Claude Code | `claude plugin marketplace add VaggelisKa/vstack`<br>`claude plugin install vstack@vaggeliska` | `/vstack:<skill>` |
| Codex | `codex plugin marketplace add VaggelisKa/vstack`<br>`codex plugin add vstack@vaggeliska` | `$<skill>` |
| Copilot CLI | `copilot plugin marketplace add VaggelisKa/vstack`<br>`copilot plugin install vstack@vaggeliska` | `/<skill>` |
| Antigravity | `agy plugin install https://github.com/VaggelisKa/vstack` | `/vstack:<skill>` |
| Gemini CLI | `gemini extensions install https://github.com/VaggelisKa/vstack` | by request |

Updating, removing, Codex sandbox settings and Copilot in VS Code: [docs/install.md](docs/install.md).

## Docs

- [Install, update and remove](docs/install.md)
- [Contributing and layout](docs/contributing.md)
- What's tested and known limits: [review](docs/review.md), [remove-comments](docs/remove-comments.md), [autonomous-merge](docs/autonomous-merge.md), [pr-writing](docs/pr-writing.md)

## License

Apache-2.0 for this repository's own work (see `LICENSE`). Bundled skills keep their upstream licenses; see `NOTICE`.
