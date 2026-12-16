# Generated worksite and independent upkeep

This development candidate composes the generated worksite root (#565),
bounded material and water procedures (#544/#546), actor evidence and
participation (#548), and the DEC635 activity implementation from #594.
It uses the source-specific scope of DEC635–638. It introduces no biological,
ecological, institutional or resource-conversion rule.

The generated root has connected places, two workshop residents, additional
annex residents, finite tools and surface loads. One resident has a declared
wipe alternative and the other has only the scrub method. The sheltered studio
and exposed annexes use the existing timed-environment procedure. Local
observations qualify the first undertaking. Each subsequent attempt uses the
existing participation owner, with at most one nonterminal task per actor.
An unavailable tool can cause a timeout, followed by a freshly witnessed
alternative or withdrawal. Physical assembly and tool recovery use the
existing owners and retain their receipts.

Run a new worksite with

```bash
python -m astra_runtime.myravant_generated_community --seed 6 --scale 1 --checkpoint room.json
```

Go east, pick up the brush, wait, and ask the residents about activity.
Resume with the same seed and scale using `--load room.json`. The terminal
uses the existing player interface. A new checkpoint cannot overwrite an
existing one.

Run the focused tests and reproduce the retained histories with

```bash
python -m pytest -q tests/test_generated_community.py
python scripts/report_myravant_generated_community.py > /tmp/community.json
cmp /tmp/community.json docs/evidence/generated_community_dec635.json
```

The report executes two seeds/scales with ordinary and player-disrupted
histories, saves and restores mid-run, compares continued digests, and checks
water and residue including the environment's recorded evaporation and
deposits. The report's player actions are test inputs. Resident responses
come from the activity and physical owners.

## Boundaries

This is a noncanonical generated worksite with bounded upkeep programs.
It does not admit Ilen or Senn as physiologically active organisms, simulate
reproduction or trophic ecology, implement general institutions or exchange,
or authorize live regional expansion. Those require the relevant existing
owner bindings and further scoped implementation. An exposed uninhabited
place is not evidence of an operating ecosystem. No new clock, stock ledger,
advancement engine or source of replenishment is introduced.

This cumulative candidate descends from #594 at
`7c68579f77a032deb92e1d6ea906c2b81cb49220`. Its PR targets main so the
required CI workflows run. Lane 01 owns integration of the overlapping
#589/#595 and #591/#594 candidates and shared terminal/checkpoint changes
in #593. This package owns the generated-community module, its focused tests,
report and evidence, and the non-owner inventory entry. It leaves the shared
terminal, clock, stock and progression files untouched. Reconcile against
Lane 01's exact integrated head before certification or merge.
