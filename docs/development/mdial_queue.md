# Offline scheduling and local test execution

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

## Approve the test selection

A queue proposal requires exact pytest node IDs fixed by the reviewed criterion.
A single exact target such as `tests/test_pair.py::test_pair[left]` is sufficient
for one parameter. For a file, class or expanded function, include the complete
reviewed inventory in the spec before computing Task.criteria and approving
the scope. For example, the following criterion requires both parameters.

```json
{"id":"pair","kind":"test","description":"Check both cases",
 "target":"tests/test_pair.py::test_pair",
 "expected_nodes":["tests/test_pair.py::test_pair[left]","tests/test_pair.py::test_pair[right]"]}
```

Inspect discovery with `python -m pytest --collect-only -q -o addopts= -- tests/test_pair.py`
in the trusted checkout. Check the inventory against the contract, parameters,
fixtures, hooks, configuration and external data. A collector can omit cases
before it reports any items. Never approve a list just because the worker
reported it. Use separate exact criteria for multiple focused subsets. A
shorter list on a broad target does not authorize filtering. Review and
reapprove changes to the inventory or its inputs.

Keep each .selection.json file with its XML, log and acceptance.json. Recovery
compares the saved records, original argv, scope and current input hashes
without running any collected code. Preserve verified historical records
using the original checkout, tools and pins. Evidence predating these traces
cannot qualify a new proposal. Do not backfill missing fields.

## Prepare a reviewed execution wave

Use this for trusted, read-only, local pytest work. The scheduler never grants
merge, gameplay, network or spending authority. A test is executable code.
Inspect its fixtures, hooks, plugins, subprocesses, writable resources and
external files before approval. The scheduler is not a sandbox.

To derive a small job graph from the register, give the requested obligations,
the exact comparison base and the real scope reference. Keep the printed plan
digest independently. In this example X03 and X04 share the X01 prerequisite.

```sh
python scripts/myravant_position.py --base "$BASE" --draft-plan "$LAB/plan.json" --for-id X03 --for-id X04 --authority "$SCOPE"
python scripts/myravant_schedule.py "$LAB/plan.json" "$LAB/jobs"
```

The draft selects one named test per row including dependencies. A smoke test
says nothing about complete acceptance. For another reviewed selection use a
version 1 JSON object containing head, base, authority and tasks. Both commits
must be full IDs, with base an ancestor of head. Every job names a unique key,
a tracked pytest target, its complete exact nodes, sorted unique needs,
sorted exclusive resource labels, external_inputs, impact and measured_ms.
Use simple lowercase resource IDs. Refer to tests/test_mdial_schedule.py for
a complete temporary example. Higher impact and measured duration sort first.
A zero duration in a generated draft means no timing preference. Review shared
selectors and exclusivity even for different files. Declare mutable parameter
inputs by path and SHA-256, including ignored files. Remove unsafe jobs or
expand dependencies before freezing. Keep one coordinator per worktree.

Compare the preview's approval digest against the reviewed execution identity,
including the actual environment, runtime, directory, plan and inputs. Retain
the approval and each later tip outside the worker directory.

```sh
python scripts/myravant_schedule.py "$LAB/plan.json" "$LAB/jobs" --approve "$APPROVAL" --workers 2
python scripts/myravant_schedule.py "$LAB/plan.json" "$LAB/jobs" --approve "$APPROVAL" --tip "$TIP" --reviewed "$CHECKED_PARENT"
```

Re-supply every still-valid reviewed fingerprint with its own --reviewed.
Independently compare each proposal, exact execution phases, XML, log, binding,
selection inputs and parent evidence before releasing its dependents. A local
coordinator review permits only dependent engineering checks. It cannot satisfy
independent technical or human gates. Never copy the proposals list straight
into the reviewed set. A clean preview with an empty ready list can still
contain failures, pending work or blocked predecessors.

Each invocation admits one wave of up to two workers with separate pytest
caches. Unknown available memory forces serial operation. Allow at least
512 MiB free disk, adequate memory and a time budget of 1 to 600 seconds.
After interruption inspect the saved intent and any published report.
Confirm the last trusted state and the interruption window before accepting
a newer tip. Never take a replacement tip on trust. Use --recover with the
reviewed approval, verified tip and prerequisites to reconcile unfinished
publication only. For a missing report wait until the child exits and the
lease expires. A successful report recovered after lease expiry is marked
late. It cannot supply a proposal or release dependent work. For a diagnosed
failure, interrupted attempt or late return, use --retry KEY with the current
approvals, verified tip and available capacity. A retry uses a new lease
generation and evidence directory. Keep every attempt. The limit remains
three attempts per task, including late returns. A changed input or revoked prerequisite requires fresh review.
Stop admission and preserve the queue to roll back. Use direct checked
execution for work outside this scope.
