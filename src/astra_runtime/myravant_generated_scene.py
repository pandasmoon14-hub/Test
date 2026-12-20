"""Public scene cues derived from the existing player evidence owner.

No task, private actor memory, physiological state or hidden history is exposed.
"""
from dataclasses import replace

from astra_runtime.domain import persistent_world_actor_evidence as evidence
from astra_runtime import myravant_actor_knowledge as knowledge


def describe_generated_scene(app, result):
    view = result.view
    if result.failure_class or view is None:
        return result
    player = app.fixture.player_entity_id
    tick = app.runtime_state.logical_time_state.logical_position
    if not knowledge._lit(app, player):
        return result
    visible = {fact.entity_id for fact in view.observation_facts if fact.entity_kind == "object"}
    history = {}
    for event in reversed(app.evidence_state.events):
        if (event.actor_id == player and event.kind == "witnessed"
                and event.target_id in visible and event.facet in ("moisture", "residue")):
            history.setdefault((event.target_id, event.facet), []).append(event)
    cues = []
    changes = []
    for fact in view.observation_facts:
        if fact.entity_kind != "object":
            continue
        for facet in ("moisture", "residue"):
            current = evidence.latest(app.evidence_state, player, fact.entity_id, facet,
                                      kind="witnessed")
            if current is None or current.tick != tick:
                continue
            if facet == "moisture" and current.value in ("wet", "dry"):
                cues.append(f"{fact.name} is {current.value}.")
            elif facet == "residue" and current.value == "present":
                cues.append(f"{fact.name} has visible residue.")
            old = next((event for event in history.get((fact.entity_id, facet), ())
                        if event.value != current.value), None)
            if old is not None:
                changes.append(f"{fact.name}: {facet} was {old.value} at step {old.tick}; "
                               f"now {current.value}.")
    interactions = []
    for fact in view.observation_facts:
        if fact.entity_kind == "actor" and knowledge.communication_route(
            app, player, fact.entity_id, "status"
        ):
            interactions.append(f"Ask {fact.name} about activity.")
    # Show only physical work committed in this interval, with the performer,
    # target and tool all visible to the player. Intentions and private task
    # states are never rendered. The existing actor owner supplies receipts.
    visible_names = {fact.entity_id: fact.name for fact in view.observation_facts}
    actions = []
    for receipt, operation, actor, intent, at in reversed(app.actor_events):
        if at < tick:
            break
        if (at != tick or operation != "physical_contribution" or actor not in visible_names
                or not isinstance(intent, tuple) or len(intent) != 3):
            continue
        owner, method, participants = intent
        if owner != "water" or method not in ("wipe", "scrub") or len(participants) != 2:
            continue
        target, tool = participants
        if (target not in visible_names or tool not in visible_names
                or not app._visible_for_actor(player, actor)):
            continue
        witness = evidence.latest(app.evidence_state, player, target, "residue", kind="witnessed")
        if witness is None or witness.tick != tick:
            continue
        verb = "wiped" if method == "wipe" else "scrubbed"
        actions.append(f"{visible_names[actor]} {verb} {visible_names[target]} with {visible_names[tool]}.")
    lines = []
    if actions:
        lines.append("Just observed: " + " ".join(dict.fromkeys(actions)))
    if cues:
        lines.append("Visible conditions: " + " ".join(dict.fromkeys(cues)))
    if changes:
        lines.append("Observed changes: " + " ".join(dict.fromkeys(changes)))
    if interactions:
        lines.append("Nearby conversation: " + " ".join(interactions))
    if not lines:
        return result
    return replace(result, view=replace(view, description=view.description + "\n" + "\n".join(lines)))
