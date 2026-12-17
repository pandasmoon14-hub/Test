# DEC635 independent upkeep — bounded implementation candidate

Authority: merged DEC635 P02-1A/P02-2A, main 4f66b76167940b9c9cac55e5728d6f8ef005a537; prior AAC v0.4 #586 comment 7570149157. No new owner, scheduler, clock, progression grant, canon or merge approval.

This tranche uses ActivityApplication's existing activity identity and stage/task records, ActorApplication._standing/_accept/_prepare_actor/_interval, participation.resolve_due, physical water and residue transitions, actor evidence, existing transaction journal and save/restore. Opt-in independent and independent-disrupted roots preserve the legacy profile and checkpoint behavior. A witnessed dirty target supports self-originated upkeep; local method choice links actual witnessed evidence. After a cleaning timeout, Oren can try an untried method on a later interval with fresh local evidence. If every method times out, Oren withdraws. An unseen alternate can leave the undertaking waiting without reserving a participation slot. Other accepted work can proceed in the meantime.

A player can clean the target during the interruption. Oren must witness and recheck the result, and receives no contribution for another actor’s work. Recovery tracks every tool Oren handled in receipt order. In the disrupted case the brush and cloth must both return to the bench before the final stage counts as resolved.

## Try a disrupted undertaking

Launch `myravant-play --locality tarrow-activities --activity-case independent-disrupted --checkpoint room.json`. Use `wait` to advance time and ask about activity near Oren. To resume, use the same profile flags with `--load room.json`. The player's last conversation remains distinct from current remote progress. Players cannot cancel another actor's self-originated work.

The independent profiles bind the updated maintenance and recovery policies on restore. Earlier draft independent saves are incompatible and are rejected. Legacy activity profiles keep their previous bindings. The saturated brush is a fixture constraint. These profiles do not implement general planning, voluntary task switching, or native skill acquisition.

Run `python -m pytest -q tests/test_play_independent_upkeep.py tests/test_play_tarrow_activity.py tests/test_play_actor_scheduling.py tests/test_play_actor_persistence.py tests/test_play_actor_knowledge.py tests/test_play_actor_transfer.py tests/test_play_actor_mutations.py` with the editable installation on the executable path.
