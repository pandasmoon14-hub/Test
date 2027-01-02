# #586 runtime integration register

## Baseline and consolidation

Inspected main `36d6823d5b7760b46125709fc8fe060bee2b5860`. DEC638
is merged via #592 (control commit `631b5dcb2f3c0bafb5c25034d077449551c9d7e3`).
It records bounded authorization and preserves DEC635–637, R4–R6 blocked,
RT-002G unauthorized, LB-R1, and the independent acceptance and merge gates.

| PR | Exact inspected head | Disposition |
|---|---|---|
| #589 | `a433a44ef71b72644f26d0fac28dff6042331420` | Ancestor of #595. Review cumulative native calibration. |
| #590 | `9a2aa2263c522c9a12ba49329af1618b752c2ecb` | Independent generated resource transport/recovery tests. Retain and test with combined world candidate. |
| #591 | `7d81ba678a2c231f6adfcc371fd5f8f0fdabb8b8` | Ancestor of #594. Review cumulative upkeep. |
| #593 | `9c16a6c65e4984d1cb4af9ac859396b22bb47506` | Separate save/trace protection; terminal overlaps #594 and #595. |
| #594 | `7c68579f77a032deb92e1d6ea906c2b81cb49220` | Cumulative #591; not ancestor of #595. |
| #595 | `9425b13ac17f97d3e3c03480ff90096aeb95bc25` | Cumulative #589; not ancestor of #594. |

All listed open heads had successful pull-request workflow runs when inspected.
#589, #590 and #591 had COMMENTED reviews; #593–595 had no submitted
reviews. No inline threads were returned. These observations do not establish
independent acceptance or merge permission. #592 is merged, not a runtime
candidate. Recheck heads and checks before any gate.

Use #595 and #594 as cumulative review units. Coordinate a new integration
branch for #593's terminal protection and both cumulative terminal changes,
then include #590's independent tests. Resolve terminal behavior explicitly
and rerun all affected journeys on the combined exact head. Do not merge
#589/#591 separately as well as their descendants. Preserve each source
candidate until the owners agree on the replacement and independent review
and owner merge authorization are complete.

## Write boundaries

| Lane | Owned changes | Coordination |
|---|---|---|
| 01 runtime | AFQR-04 logical time, WORLD-1 advancement/composition/checkpoint, bounded provider contract and tests | This branch owns these files. No edits to active lane PR branches. |
| 02 world | #590 transport/recovery tests and #594 actor activity/application, locality activity and surface-water behavior | Bind actual elapsed spans only after owner-specific qualification. Coordinate shared terminal changes. |
| 03 capabilities/organisms | #595 native calibration/selection, its tests and runtime audit | Supply qualified source/fit/consent/competency evidence through bounded providers. No implicit B0 or duration grant. |
| Shared integration | `myravant_terminal.py`, #593 save/trace protections and any public route | Single integration writer after lane handoff. Preserve uncertain-write stop and checkpoint path protection. |

## Dependency register

| Dependency | Status | Owner and next evidence |
|---|---|---|
| Logical ordering and legacy WORLD-1 | Available and locally verified | AFQR-04 existing waits and v2 checkpoint tests |
| Qualified SI spans and v5 restore | Available but uncertified | AFQR-04 opt-in profile, focused tests in `tests/test_qualified_world1_time.py` |
| World inventory and bound providers | Interface established; implementation pending | `QualifiedWorld1TemporalProvider.qualify_world` must inspect actual common-prior owners and reject unbound processes |
| Consequential boundary group | Blocked by actual technical dependency | Owner effects and time must commit together. WORLD-1 refuses ungrouped effects; lower-level preparation exposes the earliest prefix |
| B0 settlement and recovery | Interface established; implementation pending | DEC638 BIND-01A source-specific writer, actual compatible constitution and stock |
| Competency and fitting | Interface established; implementation pending | DEC638 bounded actor-local qualification, actual assessed evidence and fitting receipts |
| Shared Sense execution | Blocked by actual technical dependency | Requires source settlement, fitting, consent, observation, qualification and grouped time commitment |
| Powered LB | Blocked by missing owner authorization | DEC637 LB-R1 source/cost selection remains open |
| Independent acceptance and merge | Pending | Exact combined candidate, applicable certification, independent AC-04 and blind/human acceptance, explicit owner merge |

## Qualified temporal interface v1

`domain/persistent_world_logical_time.py` remains the AFQR-04 owner.
`create_qualified_world1_time` creates a new campaign origin only.
`prepare_qualified_world1_time` resolves a backend
`QualifiedTemporalProvider` against the common prior state. It takes exact
reduced rational SI seconds, selects the earliest limit, and records all
coincident boundaries, procedure/version, source receipt, actor, campaign,
owner-state digest, command and causal chain. A zero-duration event requires
explicit control qualification. A zero remaining consequence blocks progress.
The next span requires owner resolution receipts for every prior boundary.
The provider must verify actual source evidence and complete process inventory.
A player command cannot provide that evidence.

`commit_qualified_world1_time` requalifies the preparation. The WORLD-1
advancement adapter binds the provider to the composition digest and installs
only spans without consequential effects. Boundary effects require an
owner-specific grouped transaction and currently fail closed. No production
provider or native player/NPC action is registered by this package. The
isolated test adapter is not an authoritative owner.

The qualified WORLD-1 checkpoint uses format 5 and replays every time receipt
with a matching backend provider and campaign. Historical v2 bytes and
logical waits remain unchanged. Other checkpoint families reject the new
profile. No legacy interval conversion is supplied. The four-second DEC599
reference constant applies only to that noncanonical profile. Concurrent
actors share a span; no action contribution or recovery credit is generated
by subdivision. Physical owner equivalence and installed DEC599 journeys
remain unverified until their real providers join.
