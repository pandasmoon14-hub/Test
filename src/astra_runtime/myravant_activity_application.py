"""PLAY-TARROW-ACTIVITY-2: finite cross-goal activity over existing actor owners.

Selection is actor-local and bounded. Work, custody, environmental changes,
WORLD-1 intervals, consent and participation receipts are never owned here.
"""
from dataclasses import asdict, replace
from types import SimpleNamespace

from astra_runtime.myravant_structures_application import StructuresApplication
from astra_runtime.myravant_material_application import _transaction
from astra_runtime.domain import persistent_world_actor_participation as participation
from astra_runtime.domain import persistent_world_continuing_work as work
from astra_runtime.domain.persistent_world_material import digest, placement
from astra_runtime.kernel.record_identity import build_record_id
from astra_runtime.myravant_actor_activity import (
    ActivityRecord, canonical_activities, recovery_sources, replace_record,
)
from astra_runtime.myravant_tarrow_activity import create_activity_fixture, INDEPENDENT_CASES
from astra_runtime import myravant_actor_knowledge as knowledge


class ActivityApplication(StructuresApplication):
    checkpoint_format = "myravant.activity-2-actor-time-material-owner-journal"
    replay_methods = (*StructuresApplication.replay_methods,
                      "request_activity", "activity_status", "cancel_activity")

    @staticmethod
    def default_fixture():
        return create_activity_fixture()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.activity_records = ()
        self.activity_disclosures = ()
        self._validate_transaction()

    def _checkpoint_profile(self):
        profile = {"structures": super()._checkpoint_profile(),
                "activity_case": self.fixture.activity_case,
                "programs": [asdict(p) for p in self.fixture.activity_programs],
                "stage_policy": "finite-actor-local-alternatives-later-interval-1",
                "recovery_policy": "owner-qualified-drop-at-admitted-place-1"}
        if self.fixture.activity_case in INDEPENDENT_CASES:
            profile["independent_policy"] = "DEC635-witnessed-maintenance-fresh-alternate-2"
            profile["recovery_policy"] = "handled-tools-in-receipt-order-2"
        return profile

    def authoritative_digest(self):
        parent = super().authoritative_digest()
        if not hasattr(self, "activity_records"):
            return parent
        return digest({"structures": parent,
                       "activities": canonical_activities(
                           self.activity_records, self.fixture.activity_programs,
                           task_records=self.participation_state.records,
                           independent_events=self._independent_events()),
                       "disclosures": self.activity_disclosures})

    def _independent_events(self):
        return self.actor_events if self.fixture.activity_case in INDEPENDENT_CASES else None

    def _capture_transaction(self):
        return (super()._capture_transaction(), self.activity_records,
                self.activity_disclosures)

    def _restore_transaction(self, snapshot):
        old, self.activity_records, self.activity_disclosures = snapshot
        super()._restore_transaction(old)

    def _validate_transaction(self):
        super()._validate_transaction()
        if not hasattr(self, "activity_records"):
            return
        if self.fixture.activity_case not in {"standard", "contended", "reference", *INDEPENDENT_CASES}:
            raise ValueError("invalid activity binding")
        for program in self.fixture.activity_programs:
            p = self.actor_profile(program.actor_id)
            for stage in program.stages:
                for option in stage.options:
                    self._scope(p, option.kind, option.method,
                                option.participants, option.place_id)
        actor_receipts = {e[0] for e in self.actor_events}
        actor_receipts.update(t.receipt.receipt_id for t in
                              self.runtime_state.logical_time_state.committed_transitions)
        canonical_activities(self.activity_records, self.fixture.activity_programs,
                             task_records=self.participation_state.records,
                             receipt_ids=actor_receipts,
                             independent_events=self._independent_events())
        for item in self.activity_disclosures:
            if item[0] != self.fixture.player_entity_id or item[1] not in {
                    r.activity_id for r in self.activity_records}:
                raise ValueError("unattributed activity disclosure")

    def _scope(self, profile, kind, method, participants, place):
        if kind == "recovery":
            if (method != "drop" or len(participants) != 1
                    or participants[0] not in {o.entity_id for o in self.fixture.object_presentations}
                    or place not in {p.entity_id for p in self.fixture.place_presentations}):
                raise ValueError("unqualified actor resource recovery")
            return
        return super()._scope(profile, kind, method, participants, place)

    def _task_complete(self, task):
        if task.kind == "recovery":
            r = placement(self.state.representation, task.participants[0])
            return r.relation_type == "located_at" and r.object_entity_id == task.place_id
        return super()._task_complete(task)

    def _goal_visible_complete(self, task):
        if task.kind == "recovery":
            from astra_runtime import myravant_actor_knowledge as knowledge
            return (self._actor_place_id(task.actor_id) == task.place_id
                    and knowledge._lit(self, task.actor_id)
                    and self._visible_for_actor(task.actor_id, task.participants[0])
                    and self._task_complete(task))
        return super()._goal_visible_complete(task)

    def _prepare_actor(self, task):
        if task.kind != "recovery":
            return super()._prepare_actor(task)
        from astra_runtime import myravant_actor_knowledge as knowledge
        actor = task.actor_id
        p = self.actor_profile(actor)
        if not p.willing:
            return "invalidated", None
        self._scope(p, task.kind, task.method, task.participants, task.place_id)
        here = self._actor_place_id(actor)
        if here != task.place_id:
            if (here, task.place_id) in p.routes:
                return "action", ("physical", "move", (task.place_id,))
            return "blocked", "No admitted route reaches the return position."
        if not knowledge._lit(self, actor):
            return "blocked", "The return position cannot currently be inspected."
        obj = task.participants[0]
        if self._goal_visible_complete(task):
            return "satisfied", None
        if self.fixture.activity_case in INDEPENDENT_CASES:
            record = self._activity(actor)
            if obj not in self._return_sources(record):
                return "blocked", "No handled tool or witnessed return qualifies for this stage."
        if not self._visible_for_actor(actor, obj):
            return "blocked", "The task material is not available in this actor's context."
        relation = placement(self.state.representation, obj)
        if relation.relation_type == "carried_by" and relation.object_entity_id == actor:
            return "action", ("physical", "drop", (obj,))
        try:
            need = self._need_custody(actor, obj)
        except ValueError as exc:
            return "blocked", str(exc)
        if need is not None:
            return "action", need
        return "blocked", "The material is not under this actor's control."

    def _program(self, actor, key):
        matches = [p for p in self.fixture.activity_programs
                   if p.actor_id == actor and p.key == key.strip().casefold()]
        if len(matches) != 1:
            raise ValueError("No such declared activity for this actor.")
        return matches[0]

    def _activity(self, actor):
        matches = [r for r in self.activity_records if r.actor_id == actor]
        if not matches:
            raise ValueError("No disclosed activity has been accepted.")
        return matches[-1]

    def _selected_option(self, actor, stage, *, exclude=()):
        """Choose only among actor-qualified declared options, never a hidden stock search."""
        for option in stage.options:
            if option in exclude:
                continue
            candidate = SimpleNamespace(actor_id=actor, kind=option.kind,
                                        method=option.method, participants=option.participants,
                                        place_id=option.place_id)
            try:
                outcome, intent = self._prepare_actor(candidate)
                if outcome == "satisfied":
                    return option
                if outcome == "action":
                    result = self._fork()._execute_actor(actor, intent)
                    if result.authoritative_changed:
                        return option
            except ValueError:
                pass
        return None

    def _return_sources(self, record):
        return recovery_sources(self.activity_records, self.participation_state.records,
                                self.actor_events)[record.activity_id]

    def _pending_returns(self, record):
        resolved = {task.participants[0] for task in self.participation_state.records
                    if task.task_id in record.task_ids and task.kind == "recovery"
                    and task.status in {"completed", "externally_satisfied"}}
        return {tool: source for tool, source in self._return_sources(record).items()
                if tool not in resolved}

    def _recovery_option(self, record, stage):
        """Follow the actually completed cleaning method, not a default tool.

        The history is an owner Participation task; this metadata cannot grant
        custody or mark a return complete without the physical owner.
        """
        finished = {task_id for _, task_id, _, _ in record.stages_finished}
        cleaning = [task for task in self.participation_state.records
                    if task.task_id in finished and task.kind == "cleaning"]
        if len(cleaning) != 1 or len(cleaning[0].participants) != 2:
            raise ValueError("Recovery requires one preceding evidenced cleaning task.")
        used = cleaning[0].participants[1]
        if self.fixture.activity_case in INDEPENDENT_CASES:
            # An external cleaning can leave no tool to return. In that case
            # only an observed, already-satisfied return can resolve this stage.
            used = next(iter(self._pending_returns(record)), used)
        matches = [option for option in stage.options
                   if option.participants == (used,)]
        if len(matches) != 1:
            raise ValueError("Recovery lacks a declaration for the actual used tool.")
        return matches[0]

    def _start_stage(self, record, option):
        task = self._accept(record.actor_id, option.kind, option.method,
                            option.participants, option.place_id, record.source_actor_id)
        update = replace(record, task_id=task.task_id,
                         task_ids=(*record.task_ids, task.task_id), reason=None)
        self.activity_records = replace_record(self.activity_records, update)
        self._event("activity_stage_admitted", record.actor_id,
                    (record.activity_id, record.stage_index, task.task_id))
        return update

    def _independent_witness(self, actor, target, facet, *, after=-1):
        # Use only the actor's own admitted observations of currently accessible
        # targets; method qualification still belongs to the existing owners.
        if not knowledge._lit(self, actor) or not self._visible_for_actor(actor, target):
            return None
        return next((e for e in reversed(self.evidence_state.events)
                     if (e.actor_id, e.kind, e.target_id, e.facet)
                     == (actor, "witnessed", target, facet)
                     and e.tick == self.runtime_state.logical_time_state.logical_position
                     and e.tick > after), None)

    def _admit_independent_upkeep(self):
        for actor in self.fixture.actor_order:
            if not self.actor_profile(actor).willing:
                continue
            if any(r.actor_id == actor for r in self.activity_records):
                continue  # first bounded undertaking; no automatic new history
            try:
                other = participation.selected(self.participation_state, actor)
                if other.status in {"active", "paused", "blocked"}:
                    continue
            except participation.ParticipationRefusal:
                pass
            for program in self.fixture.activity_programs:
                if program.actor_id != actor:
                    continue
                first = program.stages[0].options[0]
                if first.kind != "cleaning" or self._actor_place_id(actor) != first.place_id:
                    continue
                observed = self._independent_witness(actor, first.participants[0], "residue")
                if observed is None or observed.value != "present":
                    continue
                token = digest([self.authoritative_digest(), actor, program.key,
                                observed.event_id])[:28]
                accepted = self._event("activity_acceptance", actor,
                                       (actor, program.key, observed.event_id))
                self.activity_records = (*self.activity_records,
                    ActivityRecord(build_record_id("actor_activity", token), actor,
                                   program.key, actor, accepted))
                break

    def _untried_options(self, record, stage):
        attempted = {(t.kind, t.method, t.participants, t.place_id)
                     for t in self.participation_state.records if t.task_id in record.task_ids}
        return tuple(m for m in stage.options
                     if (m.kind, m.method, m.participants, m.place_id) not in attempted)

    def _independent_option(self, record, stage):
        """An absent tool precludes using it, not seeing that the goal is met."""
        actor = record.actor_id
        after = -1
        if record.task_ids:
            prior = next(t for t in self.participation_state.records
                         if t.task_id == record.task_ids[-1])
            after = next(e[4] for e in reversed(self.actor_events)
                         if e[1] == "due_resolution" and e[2] == actor
                         and e[3][:2] == (prior.task_id, prior.due_intervals[-1]))
        for option in self._untried_options(record, stage):
            if self._actor_place_id(actor) != option.place_id:
                continue
            target, tool = option.participants
            goal = self._independent_witness(actor, target, "residue", after=after)
            if goal is None:
                continue
            if goal.value == "clear":
                # The ordinary due owner rechecks this observation under the
                # ordered world state. This is no claim of access to the tool.
                if self._goal_visible_complete(SimpleNamespace(actor_id=actor, **vars(option))):
                    self._event("activity_local_goal_observed", actor,
                                (record.activity_id, goal.event_id))
                    return option
                continue
            seen = self._independent_witness(actor, tool, "placement", after=after)
            if goal.value != "present" or seen is None or seen.receipt_id != goal.receipt_id:
                continue
            chosen = self._selected_option(actor, SimpleNamespace(options=(option,)))
            if chosen is not None:
                self._event("activity_local_method", actor,
                            (record.activity_id, option.method, goal.event_id, seen.event_id))
                return chosen
        return None

    def _standing(self):
        # Existing source remains in charge of any unrelated standing participation.
        super()._standing()
        independent = self.fixture.activity_case in INDEPENDENT_CASES
        if independent:
            self._admit_independent_upkeep()
        for record in tuple(self.activity_records):
            if record.status != "active":
                continue
            p = self.actor_profile(record.actor_id)
            if not p.willing:
                if record.task_id is None:
                    self.activity_records = replace_record(
                        self.activity_records, replace(record, status="withdrawn",
                                                       reason="continued consent unavailable"))
                    self._event("activity_withdrawal", record.actor_id, record.activity_id)
                continue
            program = self._program(record.actor_id, record.program_key)
            if record.stage_index >= len(program.stages):
                continue
            stage = program.stages[record.stage_index]
            if record.task_id is None:
                try:
                    other = participation.selected(self.participation_state, record.actor_id)
                    if other.status in {"active", "blocked", "paused"}:
                        continue
                except participation.ParticipationRefusal:
                    pass
                if stage.options[0].kind == "recovery":
                    # Never return a different, unused tool just because it is
                    # already resting at a plausible destination.
                    chosen = self._recovery_option(record, stage)
                elif independent and record.source_actor_id == record.actor_id and stage.options[0].kind == "cleaning":
                    chosen = self._independent_option(record, stage)
                    if chosen is None:
                        continue
                else:
                    chosen = self._selected_option(record.actor_id, stage) or stage.options[0]
                self._start_stage(record, chosen)
                continue
            current = next(t for t in self.participation_state.records if t.task_id == record.task_id)
            if current.status != "blocked":
                continue
            if independent and record.source_actor_id == record.actor_id:
                continue  # actual due reducer decides K; no early slot replacement
            used = tuple(m for m in stage.options if any(
                (t.kind, t.method, t.participants, t.place_id)
                == (m.kind, m.method, m.participants, m.place_id)
                for t in self.participation_state.records if t.task_id in record.task_ids))
            alternate = (None if stage.options[0].kind == "recovery" else
                         self._selected_option(record.actor_id, stage, exclude=used))
            if alternate is None:
                continue
            self.participation_state = participation.withdraw(
                self.participation_state, record.actor_id,
                reason="actor chose another admitted method after blocked due interval")
            self._event("activity_method_changed", record.actor_id,
                        (record.activity_id, current.task_id, alternate.method))
            self._start_stage(record, alternate)

    def _interval(self, name, args=(), kwargs=None, contribution=False):
        outcome = super()._interval(name, args=args, kwargs=kwargs,
                                    contribution=contribution)
        if not outcome.authoritative_changed:
            return outcome
        for record in tuple(self.activity_records):
            if record.status != "active" or record.task_id is None:
                continue
            task = next(t for t in self.participation_state.records if t.task_id == record.task_id)
            if task.status in {"completed", "externally_satisfied"}:
                receipt = task.contributions[-1] if task.status == "completed" else None
                if task.kind == "recovery" and self.fixture.activity_case in INDEPENDENT_CASES:
                    tool = task.participants[0]
                    self._event("activity_tool_resolved", record.actor_id,
                                (record.activity_id, task.task_id, tool,
                                 self._return_sources(record).get(tool), task.status, receipt))
                    if self._pending_returns(record):
                        self.activity_records = replace_record(
                            self.activity_records, replace(record, task_id=None))
                        continue  # The next return needs its own later due interval.
                done = (*record.stages_finished, (record.stage_index, task.task_id,
                                                   task.status, receipt))
                index = record.stage_index + 1
                program = self._program(record.actor_id, record.program_key)
                finished = index == len(program.stages)
                self.activity_records = replace_record(
                    self.activity_records, replace(record, stage_index=index, task_id=None,
                                                   stages_finished=done,
                                                   status="completed" if finished else "active"))
                self._event("activity_stage_finished", record.actor_id,
                            (record.activity_id, index-1, task.task_id, task.status))
            elif task.status == "withdrawn":
                timeout = (self.fixture.activity_case in INDEPENDENT_CASES
                         and record.source_actor_id == record.actor_id
                         and task.kind == "cleaning"
                         and self.actor_profile(record.actor_id).willing
                         and task.blocked_due >= self.actor_profile(record.actor_id).blocked_limit)
                reason = task.reason
                retry = False
                if timeout:
                    program = self._program(record.actor_id, record.program_key)
                    retry = bool(self._untried_options(record, program.stages[record.stage_index]))
                    reason = ("blocked limit; awaiting fresh local alternative" if retry
                              else "No untried cleaning method remains.")
                self.activity_records = replace_record(
                    self.activity_records, replace(record, task_id=None,
                        status="active" if retry else "withdrawn", reason=reason))
                self._event("activity_attempt_ended" if retry else "activity_withdrawal",
                            record.actor_id, (record.activity_id, task.task_id))
        return replace(outcome, post_state_digest=self.authoritative_digest())

    def _disclose_activity(self, record):
        program = self._program(record.actor_id, record.program_key)
        active = None
        if record.task_id:
            active = next(t for t in self.participation_state.records
                          if t.task_id == record.task_id)
        status = active.status if active is not None and record.status == "active" else record.status
        reason = active.reason if active and active.reason else record.reason
        message = (self.fixture.entity_name(record.actor_id) + " reports " + status
                   + " for " + program.key + "; "
                   + str(len(record.stages_finished)) + "/" + str(len(program.stages))
                   + " actual stages resolved. This is last communicated status, not remote observation.")
        if reason:
            message += " Reason: " + reason
        if self.fixture.activity_case in INDEPENDENT_CASES:
            held = []
            for tool in self._pending_returns(record):
                relation = placement(self.state.representation, tool)
                if (relation.relation_type, relation.object_entity_id) == ("carried_by", record.actor_id):
                    held.append(self.fixture.entity_name(tool))
            if held:
                message += " Still carrying " + ", ".join(held) + " for return."
        self.activity_disclosures = (*self.activity_disclosures,
            (self.fixture.player_entity_id, record.activity_id, status,
             len(record.stages_finished), reason,
             self.runtime_state.logical_time_state.logical_position))
        return message

    def request_activity(self, actor_reference, activity_reference):
        before = self.authoritative_digest()
        try:
            actor = self._actor(actor_reference)
            self._route(actor, "request")
            program = self._program(actor, activity_reference)
            if not self.actor_profile(actor).willing:
                raise ValueError("The actor declines this activity.")
            if any(r.actor_id == actor and r.status == "active" for r in self.activity_records):
                raise ValueError("The actor has an existing active activity.")
            try:
                other = participation.selected(self.participation_state, actor)
                if other.status in {"active", "paused", "blocked"}:
                    raise ValueError("The actor is busy with selected work.")
            except participation.ParticipationRefusal:
                pass
            first = program.stages[0].options[0]
            if not self._visible_for_actor(actor, first.participants[0]):
                raise ValueError("The proposed work target is not perceptible to this actor.")
            token = digest([before, actor, program.key, len(self.activity_records)])[:28]
            accepted = self._event("activity_acceptance", actor,
                                   (self.fixture.player_entity_id, program.key))
            record = ActivityRecord(build_record_id("actor_activity", token), actor,
                                    program.key, self.fixture.player_entity_id, accepted)
            self.activity_records = (*self.activity_records, record)
            message = self._disclose_activity(record)
            message += " Acceptance performs no work and reserves no tools."
        except ValueError as exc:
            return self._result(str(exc), failure="activity_request_unavailable")
        return self._metadata_result(before, "request_activity", actor, message)

    def activity_status(self, actor_reference):
        before = self.authoritative_digest()
        try:
            actor = self._actor(actor_reference)
            if self.fixture.activity_case in INDEPENDENT_CASES:
                # Remote inquiry must not reveal whether undisclosed self-directed
                # work exists. Only a locally communicated record can be repeated.
                try:
                    self._route(actor, "status")
                except ValueError:
                    disclosed_ids = {r.activity_id for r in self.activity_records
                                     if r.actor_id == actor}
                    prior = [d for d in self.activity_disclosures if d[1] in disclosed_ids]
                    if not prior:
                        return self._result("No last communicated activity is available.")
                    last = prior[-1]
                    return self._result("Last communicated activity: " + last[2]
                                        + ", " + str(last[3])
                                        + " resolved stage(s). Current remote state is unavailable.")
            record = self._activity(actor)
            try:
                self._route(actor, "status")
            except ValueError:
                prior = [d for d in self.activity_disclosures if d[1] == record.activity_id]
                if not prior:
                    raise ValueError("No last communicated activity is available.")
                last = prior[-1]
                return self._result("Last communicated activity: " + last[2]
                                    + ", " + str(last[3]) +
                                    " resolved stage(s). Current remote state is unavailable.")
            message = self._disclose_activity(record)
        except ValueError as exc:
            return self._result(str(exc), failure="activity_status_unavailable")
        return self._metadata_result(before, "activity_status", actor, message)

    def cancel_activity(self, actor_reference):
        before = self.authoritative_digest()
        try:
            actor = self._actor(actor_reference)
            self._route(actor, "control")
            record = self._activity(actor)
            if record.status != "active" or record.source_actor_id != self.fixture.player_entity_id:
                raise ValueError("This player cannot cancel that activity.")
            if not self.actor_profile(actor).willing:
                raise ValueError("The actor does not accept this cancellation.")
            if record.task_id is not None:
                self.participation_state = participation.withdraw(
                    self.participation_state, actor, reason="actor accepts activity cancellation")
            self.activity_records = replace_record(
                self.activity_records, replace(record, task_id=None, status="withdrawn",
                                               reason="actor accepts activity cancellation"))
            self._event("activity_cancelled", actor, record.activity_id)
            message = self._disclose_activity(self._activity(actor))
        except ValueError as exc:
            return self._result(str(exc), failure="activity_cancel_unavailable")
        return self._metadata_result(before, "cancel_activity", actor, message)


for _name in ("request_activity", "activity_status", "cancel_activity"):
    setattr(ActivityApplication, _name,
            _transaction(getattr(ActivityApplication, _name), _name))
