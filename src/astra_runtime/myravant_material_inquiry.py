"""Read-only explanations of local fit, joining and cleaning opportunities.

Inputs are already grounded identities. Recheck access before exposing a
relationship. Never apply a candidate, dispatch work or serialize an inquiry.
"""
from astra_runtime.domain.persistent_world_material import (
    MaterialError, TransformationWork, active_effects, placement, role,
)


def _work_options(app, target, other, method, visible):
    profile = getattr(app, "transform_profile", None)
    if profile is None or target != profile.old:
        return
    actor = app.fixture.player_entity_id
    state = app.transform_state
    selected = state.work
    name = app.fixture.entity_name
    site = app.current_place_id()
    methods = (
        ("refit", profile.tool, profile.barrier_place, "Refit"),
        ("replace", profile.spare, profile.barrier_place, "Whole replacement"),
        ("repurpose", profile.tool, profile.work_place, "Repurpose as a spacer"),
    )
    condition = role(state, target)
    if method == "repair" and condition == "fit":
        yield f"{name(target)} is already fit."
        return
    if (method in ("", "refit", "replace", "repair") and not other
            and condition == "unfit" and site == profile.barrier_place):
        support = placement(app.state.representation, target)
        if (visible(profile.trestle) and
                (support.relation_type, support.object_entity_id) != ("supported_by", profile.trestle)
                and not (selected and selected.method == "replace" and selected.stage)):
            yield f"Put {name(target)} on {name(profile.trestle)} first."
    for action, resource, place, label in methods:
        if method == "repair" and action == "repurpose":
            continue
        if method not in ("", "repair", action) or (other and other != resource) or not visible(resource):
            continue
        if method in ("", "repair") and (site != place or condition not in {"unfit", "prepared"}):
            continue
        task = TransformationWork(actor, action, target, resource)
        prefix = f"{label} with {name(resource)}"
        if selected and selected.status in {"active", "paused", "blocked", "abandoned"}:
            if (selected.actor, selected.method, selected.target, selected.resource) == (
                    actor, action, target, resource):
                task = selected
            elif selected.status != "abandoned":
                yield f"{prefix} — other work is selected."
                continue
        try:
            app._qualified(task)
        except MaterialError as exc:
            carried = placement(app.state.representation, resource)
            if ((carried.relation_type, carried.object_entity_id) != ("carried_by", actor)
                    and site == place):
                yield f"{prefix} — carry {name(resource)} to do this work yourself."
            else:
                yield f"{prefix} — {exc}"
        else:
            if task.status == "paused":
                yield f"{prefix} — resume the paused work first."
            elif task.status == "abandoned":
                yield f"{prefix} — a new agreement is required."
            else:
                if task is selected:
                    yield f"{prefix} — ready. Work on {name(target)} for one stage."
                else:
                    yield f"{prefix} — ready. {action.capitalize()} {name(target)} with {name(resource)}."


def _join_options(app, target, other, visible, *, connected_only=False):
    name = app.fixture.entity_name
    rep = app.state.representation
    for obj, surface in app.material_profile.support_pairs:
        if not connected_only and obj == target and visible(surface) and other in (None, surface):
            support = placement(rep, obj)
            if (support.relation_type, support.object_entity_id) == ("supported_by", surface):
                yield f"Resting on {name(surface)}."
            else:
                yield f"Compatible support — {name(surface)}."
    links = {(c.left, c.right, c.fastener, c.method) for c in app.connections}
    effects = active_effects(rep, app.connections, app.material_profile)
    for link in app.material_profile.fastening_pairs:
        left, right, fastener, method = link
        participants = link[:3]
        if (target not in participants or (other and other not in participants)
                or not all(map(visible, participants))):
            continue
        endpoints = f"{name(left)} to {name(right)}"
        if link in links:
            release = "untie" if method == "tie" else "unfasten"
            yield f"Connected — {endpoints}. To release, {release} {name(fastener)}."
            for effect in effects:
                if (link not in effect.connections
                        or not all(visible(x) for pair in effect.supports for x in pair)
                        or not all(visible(x) for joint in effect.connections for x in joint[:3])):
                    continue
                if effect.kind == "movement" and effect.source == app.current_place_id():
                    yield f"This assembly blocks movement {effect.direction}."
                elif effect.kind == "sight":
                    yield "This assembly blocks sight through the screen."
        elif not connected_only:
            objection = getattr(app, "connection_objection", None)
            reason = objection(left, right) if objection else None
            details = f"{method} {endpoints} using {name(fastener)}"
            if reason:
                yield f"Not connected — {details}. {reason}"
            elif any(used[2] == fastener for used in links):
                yield f"Not connected — {name(fastener)} is already in use."
            else:
                yield f"Not connected — {details}. Place both ends and carry the fastener."


def _cleaning_options(app, target, other, visible, *, clean_target=False):
    water = getattr(app, "water_profile", None)
    if water is None:
        return
    name = app.fixture.entity_name
    for method, source, tool in water.allowed_pairs:
        if method not in {"wipe", "scrub", "rinse", "soak", "collect", "wring"}:
            continue
        # Cleaning an item removes residue from it. Using a brush on a
        # different surface, soaking or wringing do not do that.
        if clean_target and (target != source or method in {"soak", "wring"}):
            continue
        if (target not in (source, tool) or (other and other not in (source, tool))
                or not visible(source) or not visible(tool)):
            continue
        syntax = {
            "wipe": "Wipe {a} using {b}", "scrub": "Scrub {a} using {b}",
            "rinse": "Rinse {a} in {b}", "soak": "Soak {b} from {a}",
            "collect": "Collect residue from {a} into {b}", "wring": "Wring {a} into {b}",
        }[method]
        label = syntax.format(a=name(source), b=name(tool))
        try:
            app._prepare_water_action(app.fixture.player_entity_id, method, (source, tool), None)
        except ValueError as exc:
            yield f"{label} — {exc}"
        else:
            yield f"{label} — ready now."


def examine_material(app, target, other=None, method=""):
    """Describe only observed parts and methods. No work, receipts or elapsed time."""
    name = app.fixture.entity_name
    visible = app._visible
    if (not visible(target) or (other and not visible(other))
            or not (app.fixture.ambient_visual_condition_for(app.current_place_id()) == "sufficient"
                    or app._bounded_local_light_available())):
        return app._result("I can't examine those parts here.", failure="material_target_unavailable")
    if other == target:
        return app._result("Compare two different items.", failure="material_comparison_unavailable")

    lines = []
    if not other and not method:
        state = getattr(app, "transform_state", None)
        fit = role(state, target) if state else None
        if fit:
            lines.append(f"Current fit — {fit}.")
            if target == app.transform_profile.spare:
                current = placement(app.state.representation, target)
                if not app._replacement_committed():
                    lines.append("A matching part still requires physical replacement work.")
                elif (current.relation_type, current.object_entity_id) == (
                        "supported_by", app.transform_profile.trestle):
                    lines.append("Replacement installed.")
                else:
                    lines.append("Replacement work completed. The spare is off its support.")
            task = state.work
            if task and task.target == target and task.actor == app.fixture.player_entity_id:
                steps = 1 if task.method == "repurpose" else 2
                label = {"replace": "replacement", "refit": "refit", "repurpose": "repurposing"}[task.method]
                lines.append(f"Your {label} is {task.status} at {task.stage}/{steps} stages.")
        if hasattr(app, "water_state") and target in dict(app.water_state.adhered):
            lines.append(f"Removable residue — {dict(app.water_state.adhered)[target]} unit(s).")

    options = []
    if method in ("", "repair", "refit", "replace", "repurpose"):
        options.extend(_work_options(app, target, other, method, visible))
    if method in ("", "disconnect"):
        options.extend(_join_options(app, target, other, visible, connected_only=method == "disconnect"))
    if method in ("", "clean"):
        options.extend(_cleaning_options(app, target, other, visible, clean_target=method == "clean"))
    if not options and not lines:
        lines.append("No compatible method is evident for that combination here."
                     if other else "I can't establish a working method from what's visible here.")
    title = name(target) + (f" and {name(other)}" if other else "")
    return app._result("\n".join((title, *lines, *dict.fromkeys(options))))
