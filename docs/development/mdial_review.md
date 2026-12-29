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

Keep the 38.1 register and generated matrix private. The register is a derived snapshot. Pair rows reflect co-occurrence in a case, not a working interaction. Decision numbers are discovery leads. Null evidence remains unverified on each axis. Retain the source hash and recheck the live ledger before assigning approval. The five stages preserve the design sequence and do not authorize progression.

Run `python -m pytest -q tests/test_mdial_review.py` for focused checks. To roll back, omit the commands and retain the original packet and acceptance loop. No runtime imports or services are needed.

## Separate installed evidence and private stage review

Produce the engineering records with the [trace procedure](mdial_operations.md).
Keep the seven neutral prompts separate from engineering materials. Ask a
fresh assessor to predict results and record exposures before opening any
trace. Preserve unsuccessful attempts. For human play capture the actual
input, output, comprehension, source identity and disposition without
coaching. These exercises do not define the seven integrated acceptance
journeys.

Use a separately pinned current supplement for the private 38.1 snapshot.
Do not publish the sources or raw participant data.

```sh
python scripts/myravant_transfer.py inventory --register "$PRIVATE" --register-pin "$SOURCE_PIN" --supplement "$SCOPE" --supplement-pin "$SCOPE_PIN" --objects "$OBJECTS" --output "$LAB/mapping.json"
```

Use the exact version 1 shape in tests/test_mdial_transfer.py with genuine
objects named by their SHA-256. Record as_of, reviewer, original register
pin, ledger object, Git head, decision records with supersession, extraordinary
and experimental items, seven journeys, ordered stages and exact counts.
Stage order is a design sequence. It does not approve a stage. The mapping
must cover every item ID under its own group, including all five stages.
Record E1 through E5 separately for each family. Supply decision IDs, exact
file hashes, related profile keys, criterion objects and per-axis review
references. Preserve null where evidence is unavailable.

Documentation, specification, implementation, reachability, execution,
persistence, player exposure, independent review and human acceptance are
separate. A file link or related profile cannot set a whole-family outcome.
Review objects bind the criterion, axis, item, reviewer, source, disposition
and evidence. The tool checks consistency and keeps external claims distinct
from verified execution. Revalidate currency and authenticity separately.
