# Portable verification with resumable evidence

Use the existing delivery protocol first. Confirm the live base, head, open
assignments, approval and checkout. The following optional command reads the
cached base and a clean checkout. It cannot see GitHub or decide authority.
Run only in a trusted checkout with Python 3.12, the matching runtime installed,
its launcher on PATH and the development dependencies. Keep a private external
directory on local storage.

```sh
python scripts/myravant_flow.py ../portable-run --base origin/main
```

The preview shows the local head, actual comparison base, verified progress,
next condition and receipt tip. Check these against the live task. With scope
to execute the portable checks, replace HEAD_SHA with the full reviewed SHA.

```sh
python scripts/myravant_flow.py ../portable-run --base origin/main --run-at HEAD_SHA --limit 2 --seconds 180 --reserve-bytes 1073741824
```

Each criterion compiles a separate context and invokes the existing acceptance
runner for a single reviewed test target. No command, write path or approval
is taken from a previous report. Save the printed tip outside the run directory.
For a later invocation use the same arguments and add --expected-tip followed by
the saved digest. Preview is also available after a restart. A changed source,
base, interpreter, runtime, environment or receipt requires investigation.
Retain failed or interrupted directories. A pending attempt has no successful
receipt and is repeated only on an explicit execution request. Wait for the
old child to exit and the previous lease to expire after a hard interruption.

Use the job directory named in each numbered receipt. context/task.json is
the compact view. Read the full sources and check the evidence in check/.
The local queue serializes these checks within a shared state directory.
Elapsed time is checked before work and bounds the new pytest subprocess.
The disk threshold is checked before admission. No background dispatch,
provider call, runtime write authority or external quota enforcement is added.
Exit 3 means a resource stop. Exit 1 indicates failure. Read the reported next
criterion even on success. A manual criterion stays external. Keep independent
review and full certification separate.

If the runner or an optional tool is unavailable, follow [chat feedback](chat_feedback.md).
Use the original packet, check and resume commands or inspect the same tracked
sources and report execution limits. Omit this command to roll back adoption.

## Continue an assignment

Start with the last checkpoint in the owning issue or pull request. Confirm live
main, head, reviews, conflicting changes, later decisions and delegated scope.
Compare `python scripts/myravant_dev.py context` with those pins. Stop reusing
an old packet when a controlling input has changed. Keep the evidence outside
the checkout. Record the controlling owner, decision, allowed paths, applicable
contracts, dependencies and first open condition together. An unresolved owner
or prerequisite blocks the dependent change. Continue other authorized work.

1. For a tracked acceptance spec use the [task compiler](mdial_task.md) with
   the actual subject, comparison base and prior check evidence when available.
   Read task.json first. Expand the definition and callers from symbols.json,
   and follow [impact leads](mdial_impact.md) to the governing sources and tests.
   Check dynamic paths manually. The resolver cannot approve writes.
2. Use the [queue](mdial_queue.md) to check dependencies and conflicts for
   explicitly scoped work. Use the runner above only for the six portable
   checks. For a different assignment use the existing [check and resume
   procedure](chat_feedback.md) with its own spec. Use the [reviewed bindings](mdial_bindings.md)
   only when the named interface and acceptance conditions match.
3. Preserve failed attempts. Resolve discrepancies before freezing. Follow
   the [delivery protocol](runtime_delivery_protocol.md) for full, platform,
   installed and independent gates. For retained evidence use the [journal
   and run history](mdial_recovery.md). For a completed pair use [witness,
   archive and handoff verification](mdial_witness.md). Record independent
   pins before moving evidence. A local pass never promotes a manual gate.
4. Record the exact head, base, owner references, changed paths, commands,
   outcomes, skipped cases, artifact locations, external digest or receipt
   tip and first unmet condition back in the same thread. For a paired study
   use the [evaluation procedure](mdial_measure.md) and keep direct usage
   unknown when unavailable. On a new host revalidate matching archives.
   Start a new run if the prior environment or paths no longer qualify.

Without a shell, use the linked feedback procedure to retrieve current sources
and the open condition. Leave executions and external observations pending.

Run checks with Python assertions enabled. Each required pytest target needs at
least one passing case, with no skips, expected failures, failures or errors.
Preserve the generated XML alongside the logs. Reopen earlier feedback using
its original tooling. For new checks use a fresh directory and the current SHA.
A coordinator proposal also requires a [pre-execution binding](mdial_queue.md).

## Production checks and recovery

[The register](mdial_register.json) extends the 28-row #635 qualification
register. Its header pins the original private source and evidence. The
original scope labels stay historical. Use a full Git history containing
the #635 merge and a clean checkout. Run from the repository root.
Keep reports, caches and independent receipt pins private and outside Git.

### Inspect

    python scripts/myravant_index.py ../index get_task_context --path scripts/myravant_assist.py
    python scripts/myravant_index.py ../index find_symbol --symbol selection_inputs
    python scripts/myravant_position.py --base origin/main

The index uses tracked Python source in src, scripts and tests. Content
digests key compressed AST observations in a trusted SQLite cache. Remove a
damaged database and rebuild. Each invocation checks the inventory, resolves
import edges and rejects dirty sources. The initial scan has a cold cost.
An in-process inventory is for one stationary checkout only. Refresh it after
any change. Coordinates are 1-based. Expand with the original file and
myravant_symbols.py. Name matches, attribute stores, inheritance, decorator
and persistence call names are leads. Follow aliases, conditional providers,
generated code and dynamic lookup manually. Catalog contracts require owner
review. No inferred writer or static route establishes authority or reachability.

The position report propagates changes through the requirement graph. An
unchanged row retains historical evidence only. Use position.coordination
with the existing queue's independently verified facts for eligible work
and conflicts. Use position.scope for an exact path allowlist comparison.
These operations cannot validate gameplay semantics or authorize changes.

### Execute and reopen

    python scripts/myravant_batch.py ../checks --head HEAD_SHA --workers 2
    python scripts/myravant_batch.py ../checks --head HEAD_SHA --tip SAVED_TIP
    python scripts/myravant_position.py --base origin/main --folder ../checks --tip SAVED_TIP

Replace HEAD_SHA with the reviewed full commit. Save each printed tip
independently. Repeat the second command using the latest tip until executed
is empty. Each invocation runs at most two isolated pytest nodes from the
fixed table. A single SQLite writer owns the directory during each wave.
Set workers to one for tight memory. The 512 MiB disk reserve and 120-second
child timeout are preflight controls, without hard memory enforcement.
Failed checks stay in the journal. Inspect them before retrying. Preserve
unpublished attempts after interruption. If state is missing or the tip is
lost, use a fresh folder and retain the original directory for review.
Only the six named checks participate. FAST reports state, STANDARD covers
focused tooling, and COMPREHENSIVE flags persistence for further review.
No route removes a gate. A restored digest is engineering evidence only.

For mutable local test data add an external_inputs object to the reviewed
acceptance specification mapping each regular checkout-relative path to its
SHA-256. Keep inputs stationary during execution. This covers declared,
including ignored, files at the boundaries. Undeclared inputs and temporary
changes between snapshots remain unqualified. Revoke old attestations and
repeat review after changes. Never infer value equality from node IDs.

### Generate and measure

Use myravant_probes.compile_probe with water, material or time. Review the
manifest and retain the digest of myravant_assist.encoded(manifest).
Call repair with the key, a private empty directory and that pin for a
preview. apply=True creates a missing probe.py. rollback=True with apply
removes only matching derived bytes in a dedicated, single-writer directory.
The tests in tests/test_mdial_probes.py exercise actual application transitions.
Use reduce_record with a fresh-state classifier, source revision, reproduction
command and evaluation limit. A local minimum depends on the classifier.

myravant_measure.observation consumes exact frozen plan bytes, their digest,
case ID, arm, ordered phase records and reviewed disposition. Supply the
independently maintained exposed set of training IDs and clusters for
confirmatory work. See tests/test_mdial_observation.py for fields. A phase
record is a workload component. Retain actual retries separately. Include
waits, review and rework. Use the existing 40-case paired analyzer only on
reviewed complete arms. Worker seconds are a proxy and cannot populate
model usage. No automatic attribution, billing inference or adoption.
