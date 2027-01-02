"""WORLD-1 integration tests use isolated evidence, never production providers."""
from dataclasses import replace
import hashlib
import json
import pytest

from tests.test_native_competency_commitment import Authority, ident, request
from tests.test_qualified_world1_time import TestProvider
from astra_runtime.myravant_play_application import MyravantPlayApplication
from astra_runtime.domain.persistent_world_logical_time import create_qualified_world1_time
from astra_runtime.domain.persistent_world_native_competency import create_native_competency
from astra_runtime.domain.persistent_world_runtime_composition import (
    digest_persistent_world_runtime_composition as digest,
    replace_persistent_world_runtime_logical_time_state,
)
from astra_runtime.domain.persistent_world_world_advancement import commit_world1_native_competency
from astra_runtime.domain.persistent_world_component_checkpoint import (
    write_persistent_world_world1_checkpoint, restore_persistent_world_world1_checkpoint,
)
from astra_runtime.domain.persistent_world_local_checkpoint_restore import PersistentWorldCheckpointEvidenceError


class WorldAuthority(Authority):
    def __init__(self, campaign, actor, root):
        super().__init__()
        self.root = root
        for table in self.tables.values():
            for key, value in table.items():
                updates = {}
                for name, v in vars(value).items():
                    if v == ident('world'):
                        updates[name] = campaign
                    elif v == ident('learner'):
                        updates[name] = actor
                table[key] = replace(value, **updates)

    def resolve(self, req):
        if req.owner_root_digest != self.root:
            raise ValueError('historical root unavailable')
        return self, ident('authority')


def test_committed_grant_restores_and_requalifies(tmp_path):
    app = MyravantPlayApplication.new()
    fixture = app.fixture
    actor = fixture.player_entity_id
    campaign = fixture.campaign_id
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state,
        logical_time_state=create_qualified_world1_time(campaign_id=campaign))
    provider = WorldAuthority(campaign, actor, digest(root))
    req = replace(request(), campaign_id=campaign, actor_id=actor, owner_root_digest=digest(root))
    prior = create_native_competency(campaign_id=campaign, actor_id=actor)
    committed, receipt, retry = commit_world1_native_competency(
        state=root, request=req, expected_digest=prior.digest(), authority=provider)
    assert not retry and committed.native_competencies[0].receipt == receipt
    assert commit_world1_native_competency(state=committed, request=req,
        expected_digest=prior.digest(), authority=provider) == (committed, receipt, True)
    path = tmp_path / 'world.json'
    write_persistent_world_world1_checkpoint(state=committed, checkpoint_path=path,
        qualification_evidence=fixture.checkpoint_qualification)
    assert json.loads(path.read_text())['format_version'] == 7
    args = dict(checkpoint_path=path, expected_campaign_id=campaign,
        expected_initial_open_states=fixture.initial_object_open_states,
        expected_initial_lit_states=fixture.initial_object_lit_states,
        expected_initial_representation_digest=fixture.provenance.initial_state_digest,
        expected_initial_representation=fixture.initial_state.representation,
        qualified_provider=TestProvider(), competency_authority=provider)
    restored = restore_persistent_world_world1_checkpoint(**args)
    assert digest(restored) == digest(committed)
    args['competency_authority'] = None
    with pytest.raises(PersistentWorldCheckpointEvidenceError):
        restore_persistent_world_world1_checkpoint(**args)
    args['competency_authority'] = provider
    material = json.loads(path.read_text())
    material['authoritative_payload']['components']['native_competencies'][0]['receipt']['evidence_ids'][0] = ident('forged')
    material['integrity_digest'] = hashlib.sha256(json.dumps(material['authoritative_payload'],
        sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode()).hexdigest()
    path.write_text(json.dumps(material, sort_keys=True, separators=(',', ':'), ensure_ascii=True))
    with pytest.raises(PersistentWorldCheckpointEvidenceError):
        restore_persistent_world_world1_checkpoint(**args)


def test_foreign_root_or_actor_cannot_install():
    app = MyravantPlayApplication.new()
    fixture = app.fixture
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state,
        logical_time_state=create_qualified_world1_time(campaign_id=fixture.campaign_id))
    actor = fixture.player_entity_id
    authority = WorldAuthority(fixture.campaign_id, actor, digest(root))
    prior = create_native_competency(campaign_id=fixture.campaign_id, actor_id=actor)
    req = replace(request(), campaign_id=fixture.campaign_id, actor_id=actor, owner_root_digest='b'*64)
    with pytest.raises(ValueError, match='common-prior'):
        commit_world1_native_competency(state=root, request=req, expected_digest=prior.digest(), authority=authority)
    assert not root.native_competencies


def test_competency_cannot_hide_an_unjoined_consequential_prefix(tmp_path):
    from tests.test_qualified_world1_time import advance, command
    from astra_runtime.domain.persistent_world_logical_time import QualifiedTemporalBoundary, serialize_persistent_world_logical_time_state
    from astra_runtime.domain.persistent_world_component_checkpoint import (
        build_persistent_world_world1_checkpoint_envelope, _canonical_bytes, _sha256_bytes,
    )
    app = MyravantPlayApplication.new()
    fixture = app.fixture
    campaign, actor = fixture.campaign_id, fixture.player_entity_id
    root = replace_persistent_world_runtime_logical_time_state(state=app.runtime_state,
        logical_time_state=create_qualified_world1_time(campaign_id=campaign))
    authority = WorldAuthority(campaign, actor, digest(root))
    req = replace(request(), campaign_id=campaign, actor_id=actor, owner_root_digest=digest(root))
    prior = create_native_competency(campaign_id=campaign, actor_id=actor)
    root, _, _ = commit_world1_native_competency(state=root, request=req,
        expected_digest=prior.digest(), authority=authority)
    boundary = QualifiedTemporalBoundary(kind="consent_expiry", remaining_si=(1, 1),
        owner_receipt_id="astra:receipt:unjoined")
    provider = TestProvider((boundary,))
    _, staged = advance(root.logical_time_state, command(), provider)
    malformed = replace_persistent_world_runtime_logical_time_state(state=root, logical_time_state=staged.state)
    path = tmp_path / "native.json"
    path.write_bytes(b"surviving checkpoint")
    with pytest.raises(PersistentWorldCheckpointEvidenceError):
        write_persistent_world_world1_checkpoint(state=malformed, checkpoint_path=path,
            qualification_evidence=fixture.checkpoint_qualification)
    assert path.read_bytes() == b"surviving checkpoint"
    envelope = build_persistent_world_world1_checkpoint_envelope(state=root,
        qualification_evidence=fixture.checkpoint_qualification)
    envelope["authoritative_payload"]["components"]["logical_time"] = serialize_persistent_world_logical_time_state(staged.state)
    envelope["integrity_digest"] = _sha256_bytes(_canonical_bytes(envelope["authoritative_payload"]))
    path.write_bytes(_canonical_bytes(envelope))
    with pytest.raises(PersistentWorldCheckpointEvidenceError):
        restore_persistent_world_world1_checkpoint(
            checkpoint_path=path, expected_campaign_id=campaign,
            expected_initial_open_states=fixture.initial_object_open_states,
            expected_initial_lit_states=fixture.initial_object_lit_states,
            expected_initial_representation_digest=fixture.provenance.initial_state_digest,
            expected_initial_representation=fixture.initial_state.representation,
            qualified_provider=provider, competency_authority=authority)
