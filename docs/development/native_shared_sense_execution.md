# DEC599 native domain candidates

This Lane 03 package extends the two existing Shared Sense domain modules.
It consumes the native B0 and qualified time owners from #600. It stages
immutable candidates for WORLD-1 to install atomically. It does not install a
source, control slot, fitting, consent, observation, interpretation or a public
command route.

## Executable transitions

- `stage_trial_start` requires completed, feedback-backed instruction and
  stages a 2 B0 settlement for a unique controlled trial. One pending trial
  per learner is permitted. `stage_trial_assessment` joins actual paid
  performance and independently assessed evidence. A failed assessment
  retains its cost and contributes no demonstrated criterion.
- `TrialReader` exposes the paid trial and owner evidence to the bounded
  competency commitment. Two completed sessions and three distinct
  demonstrated criteria are still required. The competency owner decides
  and records the grant.
- `stage_open` stages receiver payment and a control claim for exactly one
  four-second visual round. Renewal requires the same paired endpoints and
  consent, and a new payment. `stage_receive` qualifies the actual capture
  against the paid interval and current owner evidence. `stage_close`
  releases the claim on actual withdrawal or exact unpaid expiry. Previously
  spent B0 is retained.
- `restore_trials` and `restore_links` reexecute domain events against
  historically qualified owner views and compare the complete derived
  records. Their payloads are components of a future grouped WORLD-1
  checkpoint. The shared B0 owner must be restored and reconciled in the
  same global order as other owner transitions.

## Integration requirements

Lane 01 owns WORLD-1 atomic installation, actual source admission and
settlement, time, competency, and checkpoint registration. Its #601 candidate
provides the scoped competency commitment. Lane 03 provides the domain
candidates and tests here. The caller must install the returned B0 candidate,
domain history and control claims in one qualified group, recheck the common
prior root, and refuse missing owner writes. Historical adapters must resolve
the actual original root and provenance, including trial opportunity,
performance and assessment order. A claim alone never changes control.

Actual compatible B0 constitution and stock, anatomical fitting and assay,
consent, contact and metric, control, source observation and receiver
interpretation providers remain necessary. The test adapters are isolated
and do not admit Ilen or Senn as B0 sources. No generalized physical,
optical, mobile or powered receiver is authorized.

## Verification

Run `PYTHONPATH=src python -m pytest -q tests/test_native_shared_sense.py
tests/test_native_shared_sense_acquisition.py
tests/test_native_shared_sense_execution.py
tests/test_native_b0_settlement.py tests/test_native_conditioning_commitment.py`.
The new execution tests exercise native B0 and qualified WORLD-1 time with
isolated external authorities, paid instruction and three paid trials,
failure without refund, paid coverage and renewal, withdrawal and expiry,
duplicate refusal and replay tamper rejection. These tests establish staged
behavior and do not constitute an installed inhabitant journey or
independent acceptance.

Authority remains DEC599, DEC636 ACQ-01A and BIND-01A under DEC638. Preserve
DEC635–637, DUR-01A, KOE-FIT-01 and all unrelated phase and merge gates.

## Retained development evidence

- Focused #600-based candidate, 133 passed and one pytest plugin warning.
  [Log](evidence/dec599-lane03-focused.txt), SHA-256
  `4445e79b1032ecdb711acdde601f599f37e59e107c48c6b94fe70b926850f7b9`.
- Local composition with #601 at `80661d84ad5e03c247d17f94fbe44fdea61fa591`,
  70 passed and one plugin warning. The execution test additionally commits and
  restores the #601 competency grant when that separate module is present,
  and verifies refusal after a failed trial.
  [Log](evidence/dec599-lane03-combined601.txt), SHA-256
  `6652f241749e294c6f15480819d035655d7a3ac9cc2c5ef55b4788cf2c673b28`.
- The recovered review patch has SHA-256
  `17dcfd6d5cedf8a5da2b72cdc3f245b7a96acabd66af9fb149e9caf5083c9036`.
  Its four regression cases failed before correction and passed afterward.

The combined run used a separate local checkout of #601 with this domain
diff applied. It is development evidence, not exact-head certification of
either remote PR.
