# Offline scheduling experiments

Use scripts/myravant_queue.py as a local Python library. Run `python -m pytest -q tests/test_mdial_queue.py` to reproduce the synthetic cases. No scheduling service starts. No production resources, Git refs, account settings or external providers are modified.

1. Verify current revision, owner scope and accepted predecessors independently. Build Task values with canonical shared identifiers for every path, contract, interface, semantic owner, generated output and evidence dependency. Match identifiers exactly. Expand directories and aliases before entry. The planner cannot detect missing declarations.
2. Use the migration below. Revalidate coordinator inputs before claim and release.
3. ready returns a deterministic conflict-free subset. Use one trusted directory outside all worktrees for Leases. claim(task, ttl, **facts) returns a generation for up to 3600 seconds. Use separate worktrees. Pass all changed resource IDs and the original generation to release(task, generation, changed, **facts). Late or conflicting results must be discarded. Only the current exclusive integration holder should assemble the combined tree. Rerun affected checks and retain independent review before acceptance.
4. The five FakeBudget profiles accept only local simulated outcomes. A failed simulation stops the profile. There is no credential input, AI dispatcher or paid fallback. Disable by omitting the module. Archive the disposable lease database only after all work is stopped.
5. design() and design(True) allocate eight and forty paired slots. Freeze the starting tree, independent criterion, task, order and cache treatment before observation. compare requires baseline/candidate pairs of dictionaries with case, start, criterion, cache, unit, accepted, seconds and work. Include coordination, rejected attempts, retries and review in each arm. Include setup in elapsed time and enter extra candidate workload as build plus maintenance per pair. Use None for unknown work. Analyze original architecture separately. No synthetic row is development evidence.

## Version 2 migration

Drain old leases and retire v1 workers before switching. Old (key, SHA) pairs are rejected. Reverify original evidence or run again. Never fill missing fields from the new definition.

Use a clean pinned checkout. Set the required Task.criteria to assist.digest(assist.encoded(spec)) for the exact reviewed specification. The scope includes that digest, the revision, authority, kind, declarations and sorted prerequisite keys. Include versioned authority inputs and any execution settings in the declarations. Reapprove the new scope independently.

Pass definitions as a tuple of current tasks, current as the pinned SHA, approved as reviewed scope digests, resources as a Boolean, accepted as a tuple of Acceptance records and verified as independently validated record fingerprints. Supply immutable coordinator snapshots to state, ready, claim and release. Reject ambiguous snapshots. Before launching any job, obtain the binding in the trusted coordinator and pass it to the runner. Keep the checkout, environment, installed runtime and facts stable. For example, with the modules imported as queue and assist, run

```python
binding = queue.execution_binding(task, spec, repo=repo, **facts)
report = assist.acceptance(spec, output, repo=repo, binding=binding)
```

After a successful check, refresh the facts and call from_report(task, spec, path, repo=repo, **facts) with the Path to acceptance.json. This calls the existing resume validator. A candidate record alone confers no acceptance.

Only the trusted coordinator may attest a record. Recheck the original spec, retained report and logs, authorized execution provenance, source, parent fingerprints and revocations on every snapshot. Remove invalid fingerprints. A hash cannot establish provenance. Never take approved or verified from a worker. This library has no authenticated service boundary. New evidence for any predecessor invalidates prior downstream receipts and active returns. Reclaim only after expiry or valid release. Roll back by disabling the queue, never by importing v2 evidence into v1.
