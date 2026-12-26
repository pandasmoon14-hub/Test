# Rechecking verification artifacts

Use a clean checkout and the same environment and absolute paths as the original full or retained run. Inspect the original logs and source first. The command prints a canonical digest for separate trusted retention.

```sh
python scripts/myravant_witness.py ../full --output ../first.json
python scripts/myravant_witness.py ../full --expected DIGEST --output ../second.json
python -m pytest -q tests/test_mdial_witness.py
```

Replace DIGEST with the independently retained value. A newly calculated digest does not establish provenance. The command checks the ordered commands, execution result, log presence, JSON outputs and declared revision fields. Reports listed in bound_by_runner_only lack an independently recognized revision field. Verify their individual semantics and inspect skips manually. This supplements required verification. To roll back, omit the helper and use the existing verification logs directly.
