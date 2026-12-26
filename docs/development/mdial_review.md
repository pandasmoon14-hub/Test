# Offline navigation and acceptance preparation

Run from the checkout in a trusted local environment. Use fresh output filenames outside the repository. Only the packet command builds the full import graph.

```sh
python scripts/myravant_assist.py packet --task "water cleaning residue conservation" --base HEAD --output ../water.json
python scripts/myravant_review.py compact --packet ../water.json --condition "Verify the actual rinse recipient" --output ../navigation.json
python scripts/myravant_review.py query water_for_actor src/astra_runtime/myravant_water_application.py --output ../calls.json
python scripts/myravant_review.py plan --spec ../selection.json --output ../plan.json
python scripts/myravant_review.py matrix --register ../Myravant_38_Register.json --output ../coverage.json
```

HEAD compares working changes with the current commit. Use the verified main SHA for branch review. Navigation retains the catalog, guards, local evidence limits and expansion coordinates. Under `sha256_bytes_lines` the tuple gives the full file hash, byte size and line count. Expand controlling sources in full. Spelling matches can cross scopes. For executable locality registrations and round trips use the existing myravant_runtime_structure_audit.py. A match confers no write permission. A miss requires wider discovery.

For selection.json use a bounded record like this one.

```json
{"version":1,"mode":"test-only","output":"plan","steps":[
  {"id":"water","requires":[]},
  {"id":"material","requires":[]},
  {"id":"time","requires":["water"]},
  {"id":"interface","requires":[]}
]}
```

Only the four named examples in feedback_acceptance.json are bound. Requirements order review and never connect gameplay state. The reviewed acceptance content, catalog registration and test definition must agree. Recheck the source hash and owner contract before using a plan. Review supersession manually. Regenerate after a source change. Use myravant_assist.py check and resume for execution and evidence. A test plan has no execution authority.

Keep the 38.1 register and generated matrix private. The register is a derived snapshot. Pair rows reflect co-occurrence in a case, not a working interaction. Decision numbers are discovery leads. Null evidence remains unverified on each axis. Retain the source hash and recheck the live ledger before assigning approval. The five stages express acceptance goals.

Run `python -m pytest -q tests/test_mdial_review.py` for focused checks. To roll back, omit the commands and retain the original packet and acceptance loop. No runtime imports or services are needed.
