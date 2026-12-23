# Tracking evidence across revisions

Use the project's own checks when they already answer this question. For
many handoffs, the optional [check.py](../scripts/check.py) compares a
current plan with recorded results. It reads local JSON, never runs a
command from it and makes no network requests.

Work in the coordinator's worktree. If local persistence is appropriate,
run `python3 -I "${CLAUDE_SKILL_DIR}/../../lib/state_root.py" orchestrate`
from its root. Use a fresh project-specific directory under the returned
ignored folder for the plan, evidence and any handoff notes. On other hosts
substitute the folder containing SKILL.md for `${CLAUDE_SKILL_DIR}`. Share
briefs and receive results explicitly. Other worktrees have their own state.

## Example

The plan maps stable IDs to criteria and the inputs that matter. Use real
revision identifiers, including the base when it affects the comparison.
Use a content digest for dirty files. Include test configuration or device
when relevant. Keep changing progress notes and ownership outside the plan.

```json
{
  "render": {
    "criterion": "An edit preserves focus and drafts in untouched rows",
    "inputs": {"head": "a21e584", "base": "e28db90", "suite": "editor-v3"}
  },
  "edit": {
    "criterion": "Each sustained session meets the 7 ms edit budget",
    "inputs": {"runner": "desktop-A", "protocol": "stress-v2"},
    "needs": ["render"]
  },
  "polish": {
    "criterion": "Check the empty state at large text sizes",
    "inputs": {"head": "f8cc410"},
    "blocking": false
  }
}
```

Run the checker with just the plan to get the fingerprint for each check.
Send the relevant fingerprint **before** a run. Keep it with the result,
including on failure. Never relabel old results with a new fingerprint.
The coordinator records the current result per ID with a source to inspect.
Keep earlier raw samples when the criterion requires repeated trials.

```json
{
  "render": {
    "fingerprint": "<fingerprint issued for this run>",
    "status": "pass",
    "source": "editor.log, focus and draft assertions"
  }
}
```

```sh
python3 -I "${CLAUDE_SKILL_DIR}/scripts/check.py" plan.json evidence.json
```

Refresh inputs from live state first. A changed criterion or input changes
the fingerprint of that check and its dependents. A failed or missing
prerequisite blocks its dependents. A nonblocking item can still be a
required prerequisite of another check. Status is `pass`, `fail` or `open`.
The checker exits 0 when all blocking checks have current passing records,
1 for outstanding blocking work and 2 for invalid data. Retired IDs appear
separately. It cannot detect an omitted requirement, verify source contents,
compute benchmark statistics or grant permission to ship. Inspect the
evidence and live state before acting.
