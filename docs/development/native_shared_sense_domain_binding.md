# Shared Sense domain qualification

This draft implements read-only DEC599 visual-profile qualification and
DEC636 conditioning/assessment joins. It has no installed command route or
authoritative writer. Its owner projections are adapter contracts for review,
not checkpoint formats or new semantic owners.

## Binding boundaries

Lane 01 supplies AFQR04/WORLD-1 duration, AFQR01 grouped commitment and
AFQR02 attempt identity, source-specific B0 settlement and shared competency
commitment. The adapter must resolve all records at the same committed root,
verify their actual producers, versions, ordering and source constitution, and
reject missing or incompatible bindings. A proposed start and its 2 B0 debit
must commit together. A resumed session retains its original payment.

Lane 03 consumes actual AFQR16 fitted endpoints, AFQR18 contact/metric,
AFQR11 consent, AFQR19 control, AFQR20 observation, and AFQR10 interpretation.
RT010 supplies actual material allocation for fitting. The projection reader
must requalify current conditions and resolve actual historical receipts.
The proposed coverage interval and payment must be committed by the shared
owners before any capture is admitted. The domain functions do not perform
those writes. No source stock is granted by these tests.

## Checks

Run `PYTHONPATH=src python -m pytest -q tests/test_native_shared_sense.py
tests/test_native_shared_sense_acquisition.py` for isolated contracts. The
tests use in-memory owner projections and cannot certify native execution.
They cover interrupted work, distinct assessments, paid failure, identity
joins, range, consent withdrawal, expiry and duplicate delivery.

Reference evidence is the unchanged Cycle 04 packet at
`4ae8525919b73821132315e9ac51e73300dee43c`. Its 32 assertions and 27
reference tests passed; its six intentionally reproduced limitations remain
documented in the packet. The native source/owner binding, installed journeys,
replay, platform certification and independent acceptance remain pending.
DEC638 excludes PHYS-01, powered LB and general optical/mobile admission.

Lane 01 owns shared registration. Add the two domain modules as non-owners
to `tests/runtime_domain_package_manifest.py` during integration. Until that
registration lands, the strict structure audit reports both as unregistered.
