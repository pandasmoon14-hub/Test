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
