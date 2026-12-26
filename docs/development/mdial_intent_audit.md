# Diagnosing player intention reports

Run against an installed runtime matching the audit checkout. Use the SHA-256
for player-intention-assessment.json from an independently retained witness.
The checkout argument identifies the clean revision that produced that report.

```sh
python scripts/myravant_intent_audit.py ../retained/player-intention-assessment.json --expected "$report_hash" --checkout ../assessed --output ../intent-audit.json
```

The audit requires the same scorer and runtime tree. It checks the case inventory,
input order, selected interactions, state chains, final digests and matched control
starts. Adjacent repeated interaction text can represent several receipts from a
single request. Scores and counts are recomputed from the original engineering
rubric. Baseline comparisons, independent interpretation and player judgments
are outside this audit.

A completed audit writes a new report. Exit 1 with findings means the command
succeeded in locating case discrepancies. Invalid evidence fails without a new
report. Read the original trace before deciding why an action was refused. Neither
a canonical control nor a suggested wording authorizes gameplay changes. Omit the
audit to return to the original retained-only workflow.
