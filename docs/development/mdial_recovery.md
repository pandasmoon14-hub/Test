# Recovering an interrupted retained verification

Use a clean, trusted checkout, a matching installed runtime with its launcher on PATH,
and a private, local directory outside the checkout. Keep the same absolute paths,
Git checkout, interpreter and environment across invocations. Run one writer only.

```sh
python scripts/myravant_dev.py verify --profile retained --journal --output ../records --stop-after 2
python scripts/myravant_dev.py verify --profile retained --resume --output ../records
python scripts/myravant_witness.py ../records --output ../witness.json
```

Omit the optional stop for a continuous run. Exit 3 means a requested pause with
work remaining. Exit 1 means command failure or missing output. Inspect the log and
journal before an explicit retry. Invalid input or stale evidence requires investigation.
Retain invalid directories intact and start a new run for changed inputs. No import of
legacy partial executions. Full pytest stays indivisible and must restart after interruption.

The existing workflow determines every command. The atomic journal snapshot contains
an ordered chain of successful receipts, failure history and the current pending index.
On POSIX the report process inherits the advisory lock. Wait for the original job to
exit. An uncommitted attempt moves to a separate directory and runs again, even when
it left valid JSON. This depends on isolated, repeatable reports with no external writes.
On Windows a lost worker cannot be confirmed dead after a hard interruption, so start
fresh in that case. Graceful pauses and recorded failures are resumable.
Directory fsync is POSIX only. Use storage with local locking and atomic replacement.

Resume checks the clean commit, tree, cached base, guidance, runner, interpreter,
package versions, selected module origins, runtime Python files and launcher, and
a hash of execution-related environment options. It rechecks each receipt, command,
log and JSON report before reuse and again before final publication. The runner cannot
detect transient changes reverted between checks, every native library or host setting,
or malicious rewrites of both local records and their hashes. Preserve the printed
witness digest independently before moving evidence. Use myravant_archive.py with
--profile retained, --checkout and --expected to check a relocated copy.

An assembled verification.json describes local commands only. Preserve platform,
installed journeys, independent review, blind and human gates. For rollback omit
both flags and use an empty directory with the original runner. No CI or runtime
configuration changes are required.

## Resource checks and execution history

Pass positive integers with --seconds and --reserve-bytes to the retained journal.
Before starting each new command the runner checks elapsed monotonic time and the
free bytes on both the evidence volume and Python temporary volume. A failed check
pauses with exit 3, preserving committed receipts. These are admission checks.
A running command can exceed the time or space threshold. The checks do not meter
purchased credits, stop other software, or permit any additional model calls.

After a pause, recorded failure or completion, run

```sh
python scripts/myravant_runs.py ../records --history ../history
```

Keep this local database separate from evidence. The reader requires the same
source and environment and takes the exclusive lock. Repeated imports update one
row per run identity. The reader rejects a shorter or conflicting prefix, loss of
a previously recorded final report or regression of the failure count. It does
not authorize execution or replace independent witness custody. Reports count
successful output and log bytes, successful command time and known failed attempts
separately. Setup, lost uncommitted attempts and orchestration costs are excluded.
Discarding the database loses history only. Existing journal evidence remains
independently verifiable.

Run with Python assertions enabled in the coordinator and children. Each recorded
failure retains its log and any partial output under its own attempt directory.
Preserve those directories through retries and relocation. Resume and witnessing
reject missing or altered bytes. Keep legacy journals with unbound failures for
inspection and start a fresh run if new evidence is required.
