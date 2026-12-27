# Rechecking verification artifacts

Use a clean checkout and the same environment and absolute paths as the original full or retained run. Inspect the original logs and source first. The command prints a canonical digest for separate trusted retention.

```sh
python scripts/myravant_witness.py ../full --output ../first.json
python scripts/myravant_witness.py ../full --expected DIGEST --output ../second.json
python -m pytest -q tests/test_mdial_witness.py
```

Replace DIGEST with the independently retained value. A newly calculated digest does not establish provenance. The command checks the ordered commands, execution result, log presence, JSON outputs and declared revision fields. Reports listed in bound_by_runner_only lack an independently recognized revision field. Verify their individual semantics and inspect skips manually. This supplements required verification. To roll back, omit the helper and use the existing verification logs directly.

## Recover a full run after a workspace change

Use the separately recorded digest from the original witness and the clean original
revision. Keep the extracted directory outside the checkout. Run the helper from
the tooling branch with the original checkout as a separate argument.

```sh
python scripts/myravant_archive.py ../saved/full --checkout ../original --expected DIGEST
```

The input report and pytest log must match the previously witnessed bytes.
The helper reads only fixed relative filenames. It checks the original interpreter
and recorded command as data. It never invokes archived commands or follows the
recorded log location. Branch labels, absolute paths and today's interpreter may
differ. The comparison covers only verification.json and 00-pytest.log.
Review campaign artifacts separately. This cannot establish trust in a new
digest, replace retained checks, authorize another head or certify a run.
Use the original strict witness command for live verification.

For a complete retained run use the same command with `--profile retained`
and its own independently preserved digest. The clean checkout supplies the
ordered retained command list. All logs, JSON reports and verification.json
must be present under the relocated folder and match the original witness.
The original path is used only to reconstruct expected arguments. A report
in bound_by_runner_only has no recognized independent revision field.
Partial runs cannot be recovered this way. Review the underlying semantics
separately. Omit this flag to retain the default full-suite comparison.

## Pair the local profiles and preserve actor evidence

For a full run that produced all three actor campaigns and the separate assessor
report, run this optional read-only check from the tools checkout. Supply the
clean source checkout and both previously recorded witness digests. The original
profiles can come from different environments. Review that difference explicitly.

```sh
python scripts/myravant_handoff.py --checkout ../source --full ../full --full-pin "$FULL_PIN" --retained ../retained --retained-pin "$RETAINED_PIN"
```

Review the four original actor reports at capture time and preserve the returned
digest independently. Repeat the command after relocation with
`--expected "$HANDOFF_PIN"`. The initial digest binds the actor bytes from that
point forward. Neither earlier witness authenticates those extra files. The
helper compares recorded repeats, variant identities, stated predicates and
limits. It checks the required v1 fields, nested revision and completion,
save and restart continuity, repeated traces and final digests. The initial
arrival observation can change state before the first command. These checks
cannot establish that a report came from a genuine execution. Read from stable, trusted
copies. Preserve the original logs and investigate skips and expected failures.

This does not certify a build, confer independent or human acceptance, re-run
commands or authorize merging. Older archives without these reports can still
use the individual comparison commands above. No changes to their format or to
the delivery gates are required.

For first capture, the v1 actor check also requires the named objective and
predicate sets from the campaign and assessor code. Both repeats must contain
every field. Duplicate JSON keys are rejected. Reconcile any change to those
sets before accepting a new capture. A matching field inventory does not prove
execution or establish independent provenance.
