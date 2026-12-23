"""Reconcile local acceptance records. Reads data only, never runs checks."""
import argparse
import hashlib
import json
import sys
from graphlib import TopologicalSorter
from pathlib import Path


def text(value):
    return isinstance(value, str) and bool(value.strip())


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if not text(key) or key in obj:
            raise ValueError(f"empty or repeated key: {key!r}")
        obj[key] = value
    return obj


def read(path):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected an object keyed by check ID")
    return data


def dependencies(plan):
    if not plan:
        raise ValueError("empty plan")
    graph = {}
    for key, check in plan.items():
        if not isinstance(check, dict) or check.keys() - {"criterion", "inputs", "needs", "blocking"}:
            raise ValueError(f"{key}: expected criterion, inputs and optional needs, blocking")
        inputs = check.get("inputs")
        if not text(check.get("criterion")) or not isinstance(inputs, dict) or not inputs:
            raise ValueError(f"{key}: expected a criterion and nonempty inputs")
        if not all(text(value) for value in inputs.values()):
            raise ValueError(f"{key}: use nonempty strings for input revisions")
        if not isinstance(check.get("blocking", True), bool):
            raise ValueError(f"{key}: blocking must be a boolean")
        needs = check.get("needs", [])
        if not isinstance(needs, list) or not all(text(n) and n in plan for n in needs):
            raise ValueError(f"{key}: needs must list existing check IDs")
        graph[key] = sorted(set(needs))
    return graph


def reconcile(plan, evidence):
    graph = dependencies(plan)
    checks = {}
    outstanding = []
    for key in TopologicalSorter(graph).static_order():
        check = plan[key]
        # A change in priority alone doesn't invalidate measurements.
        upstream = {n: checks[n]["fingerprint"] for n in graph[key]}
        scope = [check["criterion"], check["inputs"], upstream]
        content = json.dumps(scope, sort_keys=True, separators=(",", ":"))
        fingerprint = hashlib.sha256(content.encode()).hexdigest()
        status = "missing"
        if key in evidence:
            record = evidence[key]
            if (not isinstance(record, dict) or not text(record.get("fingerprint"))
                    or not text(record.get("source")) or record.get("status") not in ("pass", "fail", "open")):
                raise ValueError(f"{key}: expected fingerprint, source and status (pass, fail or open)")
            status = record["status"] if record["fingerprint"] == fingerprint else "stale"
        blocked_by = [n for n in graph[key] if checks[n]["status"] != "pass"]
        if blocked_by and status == "pass":
            status = "blocked"
        checks[key] = {"fingerprint": fingerprint, "status": status, "blocked_by": blocked_by}
        if check.get("blocking", True) and status != "pass":
            outstanding.append(key)
    return {"checks": checks, "outstanding": outstanding, "retired": sorted(evidence.keys() - plan.keys())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("evidence", type=Path, nargs="?")
    args = parser.parse_args()
    try:
        result = reconcile(read(args.plan), read(args.evidence) if args.evidence else {})
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 1 if result["outstanding"] else 0


if __name__ == "__main__":
    sys.exit(main())
