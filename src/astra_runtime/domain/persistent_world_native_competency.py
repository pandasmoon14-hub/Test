"""DEC599 visual-method commitment against independently committed evidence.

This bounded owner grants only the named method. The authority resolves actual
historical owner records at a named world root. There is no production authority
or installed action in this module, and no attribute, XP or generic skill grant.
"""
from dataclasses import dataclass, replace
import json
from typing import Protocol

from astra_runtime.domain.native_shared_sense_acquisition import METHOD, acquisition_evidence
from astra_runtime.domain.persistent_world_native_b0 import _hash, _id

PROFILE = "dec599-visual-competency-v1"


class NativeCompetencyError(ValueError):
    pass


@dataclass(frozen=True)
class CompetencyRequest:
    command_id: str
    campaign_id: str
    actor_id: str
    owner_root_digest: str
    sessions: tuple[str, ...]
    trials: tuple[str, ...]

    def material(self):
        for value in (self.command_id, self.campaign_id, self.actor_id):
            _id(value)
        if (type(self.owner_root_digest) is not str or len(self.owner_root_digest) != 64
                or any(c not in "0123456789abcdef" for c in self.owner_root_digest)):
            raise NativeCompetencyError("invalid world root digest")
        for ids in (self.sessions, self.trials):
            if type(ids) is not tuple or len(set(ids)) != len(ids):
                raise NativeCompetencyError("identities must be distinct tuples")
            for identity in ids:
                _id(identity)
        return dict(vars(self))


@dataclass(frozen=True)
class CompetencyReceipt:
    request: CompetencyRequest
    evidence_ids: tuple[str, ...]
    authority_receipt_id: str
    pre_digest: str
    post_digest: str

    def material(self):
        return {"request": self.request.material(), "evidence_ids": self.evidence_ids,
                "authority_receipt_id": self.authority_receipt_id,
                "pre_digest": self.pre_digest, "post_digest": self.post_digest}


@dataclass(frozen=True)
class NativeCompetencyState:
    campaign_id: str
    actor_id: str
    receipt: CompetencyReceipt | None = None

    def digest(self, evidence=None):
        if evidence is None and self.receipt is not None:
            evidence = {"request": self.receipt.request.material(),
                        "evidence_ids": self.receipt.evidence_ids,
                        "authority_receipt_id": self.receipt.authority_receipt_id}
        return _hash({"profile": PROFILE, "campaign_id": self.campaign_id,
                      "actor_id": self.actor_id, "grant": evidence})


class CompetencyAuthority(Protocol):
    """Resolve a verified common root, producer records and historical versions.

    The reader must authenticate all owner projections, including their causal
    order, trial timing and current actor binding. Never accept player-supplied
    projections. Replays must resolve the original root and source receipts.
    """
    def resolve(self, request: CompetencyRequest): ...


def create_native_competency(*, campaign_id, actor_id):
    _id(campaign_id)
    _id(actor_id)
    return NativeCompetencyState(campaign_id, actor_id)


def commit_native_competency(*, state, request, expected_digest, authority):
    if not isinstance(state, NativeCompetencyState) or not isinstance(request, CompetencyRequest):
        raise NativeCompetencyError("invalid competency request or state")
    material = request.material()
    if (request.campaign_id, request.actor_id) != (state.campaign_id, state.actor_id):
        raise NativeCompetencyError("foreign competency actor or campaign")
    if state.receipt is not None:
        if state.receipt.request == request:
            return state, state.receipt, True
        raise NativeCompetencyError("method already acquired or conflicting retry")
    if state.digest() != expected_digest:
        raise NativeCompetencyError("stale competency state")
    reader, authority_receipt = authority.resolve(request)
    _id(authority_receipt)
    evidence = acquisition_evidence(reader, request.campaign_id, request.actor_id,
                                    request.sessions, request.trials)
    if len(evidence) != 3:
        raise NativeCompetencyError("two completed sessions and three demonstrated trials required")
    for identity in evidence:
        _id(identity)
    post = state.digest({"request": material, "evidence_ids": evidence,
                         "authority_receipt_id": authority_receipt})
    receipt = CompetencyReceipt(request, evidence, authority_receipt, state.digest(), post)
    return replace(state, receipt=receipt), receipt, False


def serialize_native_competency(state):
    return {"profile": PROFILE, "campaign_id": state.campaign_id, "actor_id": state.actor_id,
            "receipt": None if state.receipt is None else state.receipt.material(), "digest": state.digest()}


def restore_native_competency(material, *, campaign_id, actor_id, authority):
    try:
        if material["profile"] != PROFILE or (material["campaign_id"], material["actor_id"]) != (campaign_id, actor_id):
            raise NativeCompetencyError("foreign or incompatible competency")
        state = create_native_competency(campaign_id=campaign_id, actor_id=actor_id)
        if material["receipt"] is not None:
            raw = material["receipt"]["request"]
            req = CompetencyRequest(**{**raw, "sessions": tuple(raw["sessions"]), "trials": tuple(raw["trials"])})
            state, _, _ = commit_native_competency(state=state, request=req,
                                                    expected_digest=state.digest(), authority=authority)
        if json.dumps(serialize_native_competency(state), sort_keys=True) != json.dumps(material, sort_keys=True):
            raise NativeCompetencyError("competency history does not reproduce")
        return state
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise NativeCompetencyError("invalid competency checkpoint") from exc
