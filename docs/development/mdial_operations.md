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
