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
