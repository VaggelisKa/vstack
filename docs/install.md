# Install, update and remove

The install commands are in the [README](../README.md#install). This page covers the rest, per harness.

## Claude Code

- Update: `claude plugin marketplace update vaggeliska`, then `claude plugin update vstack@vaggeliska`, then restart or run `/reload-plugins`. `marketplace update` alone refreshes the listing, not the installed plugin.
- Auto-update is off for third-party marketplaces: `/plugin` → Marketplaces → vaggeliska → Enable auto-update.
- Remove: `claude plugin uninstall vstack@vaggeliska`.
- The plugin has no `version`; Claude Code versions it by commit. `claude plugin list` shows the installed SHA.

## Codex

- Update: `codex plugin marketplace upgrade vaggeliska`.
- Remove: `codex plugin remove vstack@vaggeliska`.

If Codex misses a skill on a plain-language request, check
`codex features list` for `omit_skill_descriptions`. When enabled, Codex
can see skill names before opening them but may lack their descriptions.
Run `codex --disable omit_skill_descriptions` to include descriptions for
all available skills in one CLI session. This uses more context. To select
one skill directly, name it in your prompt, for example `$orchestrate`.

On the default `workspace-write` sandbox, `babysit`, `autonomous-merge` and PR-scope `review` need:

- `network_access = true`, for `gh` and `git fetch`/`push`.
- A writable `.git`: per-command approval, or `writable_roots` for the main checkout's `.git`. A linked worktree stays read-only even then.

Non-PR `review` needs neither; it writes to `.vstack/`.

Start the agent at the repo or worktree root. If the first `.vstack` write fails, the skill stops with `start the agent at the repo or worktree root`. The skills report `network-blocked` only when `CODEX_SANDBOX_NETWORK_DISABLED` is `1` (`CODEX_SANDBOX=seatbelt` is a further sign on macOS); any other connect failure is treated as offline. A blocked command stops the skill with the named fix after one approved retry. Details: `skills/babysit/references/sandbox.md`.

## GitHub Copilot

CLI (verified with 1.0.104):

- Update: `copilot plugin marketplace update vaggeliska`, then `copilot plugin update vstack@vaggeliska`.
- Remove: `copilot plugin uninstall vstack`.
- Invoke a skill by name, e.g. `/review` (per the docs; not run in a session).

VS Code (experimental, untested): with `chat.plugins.enabled`, add `"chat.plugins.marketplaces": ["VaggelisKa/vstack"]` to settings, install from the Extensions view (`@agentPlugins`), or run "Chat: Install Plugin From Source" with the Git URL. Skills appear as `/vstack:<skill>`.

Cloud agent (untested): in the target repo's `.github/copilot/settings.json`, set

```json
{
  "extraKnownMarketplaces": {"vaggeliska": {"source": {"source": "github", "repo": "VaggelisKa/vstack"}}},
  "enabledPlugins": {"vstack@vaggeliska": true}
}
```

A project or personal skill with the same name silently overrides the plugin's.

## Antigravity

- Update: uninstall and install again.
- Remove: `agy plugin uninstall vstack`.

## Gemini CLI

Install and discovery tested with 0.65.0; skills not run in a session. Skills are activated by the model when a request matches; `gemini skills list` shows them.

- Update: `gemini extensions update vstack`.
- Remove: `gemini extensions uninstall vstack`.

How updates behave depends on the install type shown by `gemini extensions list`:

- `Type: git` (installed from the GitHub URL): compares your commit with the repo's `HEAD`. This is the one to use.
- `Type: local` (installed from a path): a copy that only updates when that folder's `gemini-extension.json` version changes. Reinstall from the URL to switch to `git`.
- `Type: link` (`gemini extensions link`): reads the folder live, so `git pull` updates it; `gemini extensions update` always says "already up to date".

## Using the skills

- `babysit` merges only when asked: `/babysit <pr> merge`, "and merge when green", or `--merge`.
- `autonomous-merge` merges without asking; `/autonomous-merge <pr> no-merge` stops at ready. Bitbucket PRs are handed back for you to merge.
- `lesson`: `/lesson` teaches the session just had; `/lesson 42` adds what PR 42's review taught; `/lesson 42 pdf` also tries a local Chrome to write the PDF.
- `pr-writing`: `/pr-writing 14`, `/pr-writing 14 description`, or "draft a reply to dave" to post nothing.
- `babysit` and `autonomous-merge` word replies with `pr-writing`'s rules and refresh a PR description their fixes made stale.
- They work alongside other fixers (people, Copilot, Codex, Claude): they act only once the PR is settled, skip items someone else claimed, and merge only with nothing claimed.
- `review` and `babysit` record each PR's outcome in `<repo>/.vstack/<pr>/<skill>.json` (git-ignored); read it with the skill's `scripts/read-result.py`. Old `.git/vstack/` files from earlier versions are unused and can be deleted.
