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
