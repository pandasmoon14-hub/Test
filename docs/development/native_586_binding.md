# #586 • DEC635–637 development binding

Base 4f66b76167940b9c9cac55e5728d6f8ef005a537. The selected fields in
myravant_native_selection.py come from docs/development/koe_cycle03/cycle04_selected_profiles.json
at b1f55e28487608874f7fd2b012a69146405334c8. Original sheet identity is the
package's byte-verified SHA-256. No independent original-file rehash here.
Historical selection labels in those inputs have no gating role.

Run `myravant-play --locality native --native-player Ilen --checkpoint room.json`.
Try profile self, profile partner, calibrate self, calibrate partner, check self,
check partner, check shared sense, save, exit. Repeat the fixture flags with
--load room.json. Optional --native-seed generates a partner ID, swaps the
starting roles for odd seeds and selects a hypothetical load and habitat case
per pair of seeds. These cases exercise boundary conditions. They confer no
asset, perception, knowledge or earned credit. Both sheets are public
development inputs. No general NPC autonomy is exercised.

## Reading the reference checks

With the default pair, `check partner` shows Senn's maximum L1 gait.
The [selected power budget](../../src/astra_runtime/myravant_native_selection.py)
places the controller (0.5 W), pickup (0.2 W), conditioner (0.1 W),
stance (0.2 W) and drive (0.9 W) on one 2 W supply. That totals 1.9 W.
Adding a 1 W tap would exceed delivery. The 0.1 m reference at 0.01 m/s
needs 19 J over 10 s. The alternate 18.05 J would run out at 9.5 s and
at most 0.095 m, before a further powered sample. Neither case supplies
energy, moves the actor, advances the clock or verifies contact.

| Seed pair | Senn | Ilen |
| --- | --- | --- |
| 0, 1 | 5 V and 0.1 kg, still needs qualified support and a live core | 1,200 mg, 8 mg/s exchange matches moderate demand |
| 2, 3 | 5.3 V outside the supply envelope | 160 mg protected reserve blocks elective work even at zero net demand |
| 4, 5 | 0.11 kg exceeds the load limit | 400 mg warning, compression 0.2 halves exchange to 4 mg/s |

The three pairs repeat with different partner IDs. The selection digest in
`myravant_native.py` covers the sorted-key JSON array of VERSION, SHEET,
ORIGINALS, AQ, N1, GAIT, SUPPLY and THERMAL in that order, using Python's
default JSON spacing and UTF-8. It excludes the seed and roles. The existing
`koe-1` campaign binding still includes the assigned IDs, roles and case.
The read-only arithmetic and trace corrections leave that binding and
WORLD-1 checkpoint bytes unchanged.

## Writer and refusal inventory

* AFQR-08/16/17/18/19 admission uses myravant_terminal.main →
  create_native_fixture → create_tarrow_fixture →
  create_persistent_world_entity_location_representation. Two distinct existing
  character entities have located relations. No carried equipment. Fixture
  version koe-1 binds selected inputs, role mapping and sample into campaign
  identity. MyravantPlayApplication.new initializes the existing WORLD-1
  state. FixtureProvenanceReceipt describes initialization. This is placement,
  never biological formation or proof of powered continuity.
* run_terminal parses session commands and sends exact development requests
  to route_native_request before generic intentions. The native_request API
  returns the same PlayApplicationResult. Optional trace records distinguish
  native_profile, native_check and native_calibrate from unsupported input.
  All return equal digests through _write_durable_result.
  save → MyravantPlayApplication.save → persistent_world_component_checkpoint
  write_persistent_world_world1_checkpoint returns checkpoint_digest.
  restore_persistent_world_world1_checkpoint checks expected campaign identity.
  Before the launcher opens a trace or the terminal displays the room,
  validate_native_calibration requires the initial WORLD-1 digest and
  empty transition histories. Lighting and extinguishing the lamp returns
  the initial digest, but both receipts still disqualify the save.
* AFQR-02/19 can reproduce only the fixed KOE-2A tactile arithmetic here.
  kernel/rng_interface constructs invocation and result records. No installed
  draw and competency commitment route was found. N1 comparator prediction
  is independent of a measured assay (D04).
* AFQR-01/02/04 and RT-010 custody track whole assets and relations.
  domain/resource_consequence_math declares proposals only. No compatible
  executable stock writer was found for formation, reservation, debit,
  cancellation, recovery or development. No extraordinary source on either
  sheet. Neither J nor AQ supplies B0. D01/D02/D05 preclude inferring power,
  gait or formation from the fixture. D03 blocks elective work even at net
  zero on the protected boundary. D06/D07 have no allocation or port path.
* WORLD-1 persistent_world_logical_time owns logical wait position.
  myravant_tarrow_time declares physical-interval-1 and no conversion to
  seconds or hours. No duration pricing. #548 ActorApplication._scope
  qualifies cleaning/assembly. Participation and persistent_world_actor_evidence
  do not grant training, endpoint fit, consent or source perception.
  No AFQR-10/19/20 advancement reducer accepting these records was located.
* Capability packet 4ae8525919b73821132315e9ac51e73300dee43c is reference
  evidence. DEC636 supersedes its conditional settlement. First blocked
  conditioning transition requires the actual compatible learner stock writer
  atomically debiting 2 B0 and linking a unique viable session. A two-hour
  interruption must retain progress and zero remaining from two absent supply.
  Resume costs zero and requires actual feedback through four qualified
  hours. No such session, fit, control, perception or learning is simulated here.

No PHYS-01, powered Veyran, general phase change, canon, acceptance, merge,
milestone completion or change to Iri-before-skiff.
