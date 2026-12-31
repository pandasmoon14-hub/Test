"""A refused service change cannot append a receipt or invalidate a campaign."""
import pytest

from astra_runtime import myravant_service_commitment as service
from astra_runtime.myravant_service_application import (
    ServiceApplication, execute_service_locality_request,
)
from astra_runtime.myravant_shared_campaign_application import (
    SharedCampaignApplication, execute_shared_campaign_request,
)


def _offer(cls, path):
    app = cls.new(checkpoint_path=path)
    for direction in ("south", "west"):
        assert app.move(direction).authoritative_changed
    assert app.offer_service().authoritative_changed
    return app, service.latest(app.service_state).terms


def _refused(app, operation, failure):
    before = app.authoritative_digest()
    history = app.journal
    saved = app.checkpoint_path.read_bytes()
    result = operation()
    assert result.failure_class == failure
    assert not result.authoritative_changed and result.receipt_id is None
    assert result.pre_state_digest == result.post_state_digest == before
    assert app.authoritative_digest() == before
    assert app.journal == history
    assert app.checkpoint_path.read_bytes() == saved


@pytest.mark.parametrize("cls,route", [
    (ServiceApplication, execute_service_locality_request),
    (SharedCampaignApplication, execute_shared_campaign_request),
])
def test_declined_terms_never_create_work_or_break_restart(cls, route, tmp_path):
    path = tmp_path / "campaign.json"
    app, terms = _offer(cls, path)
    suffix = f" tali service version {terms.version} fingerprint {terms.fingerprint}"
    assert route(app, "decline" + suffix)[1].authoritative_changed
    tasks = app.participation_state.records
    for response in ("accept", "decline"):
        _refused(app, lambda: route(app, response + suffix)[1],
                 "service_decision_unavailable")
    assert app.participation_state.records == tasks
    _refused(app, lambda: route(app, "withdraw tali service")[1],
             "service_withdrawal_unavailable")
    restored = cls.restore(checkpoint_path=path)
    assert restored.authoritative_digest() == app.authoritative_digest()
    assert restored.participation_state.records == tasks
    assert restored.offer_service().authoritative_changed
    next_terms = service.latest(restored.service_state).terms
    assert next_terms.version == terms.version + 1
    _refused(restored, lambda: route(restored, "accept" + suffix)[1],
             "service_decision_unavailable")
    assert restored.respond_service(next_terms.version, next_terms.fingerprint).authoritative_changed
    assert restored.wait().authoritative_changed


def test_rejected_replacement_or_second_withdrawal_keeps_real_work(tmp_path):
    path = tmp_path / "work.json"
    app, terms = _offer(ServiceApplication, path)
    assert app.respond_service(terms.version, terms.fingerprint).authoritative_changed
    _refused(app, app.offer_service, "service_offer_unavailable")
    assert app.wait().authoritative_changed
    assert app.withdraw_service().authoritative_changed
    _refused(app, app.withdraw_service, "service_withdrawal_unavailable")
    restored = ServiceApplication.restore(checkpoint_path=path)
    assert restored.authoritative_digest() == app.authoritative_digest()
    assert restored.service_state == app.service_state
    assert restored.participation_state == app.participation_state


def test_receipt_refusal_restores_actor_participation_before_retry(tmp_path, monkeypatch):
    path = tmp_path / "tasks.json"
    app, terms = _offer(SharedCampaignApplication, path)

    def reject(*args, **kwargs):
        raise ValueError("rejected actor receipt")

    def accept():
        return app.respond_service(terms.version, terms.fingerprint)

    with monkeypatch.context() as patch:
        patch.setattr(service, "decide", reject)
        _refused(app, accept, "service_decision_unavailable")
    assert accept().authoritative_changed
    with monkeypatch.context() as patch:
        patch.setattr(service, "withdraw", reject)
        _refused(app, app.withdraw_service, "service_withdrawal_unavailable")
    assert app.withdraw_service().authoritative_changed
    restored = SharedCampaignApplication.restore(checkpoint_path=path)
    assert restored.authoritative_digest() == app.authoritative_digest()
    assert service.latest(restored.service_state).state == "withdrawn"


def test_late_handoff_refusal_preserves_the_peg_for_retry(tmp_path, monkeypatch):
    path = tmp_path / "handoff.json"
    app, terms = _offer(ServiceApplication, path)
    assert app.respond_service(terms.version, terms.fingerprint).authoritative_changed
    for _ in range(8):
        if service.latest(app.service_state).state == "eligible":
            break
        assert app.wait().authoritative_changed
    assert service.latest(app.service_state).state == "eligible"
    assert app.pickup("Service Workshop Peg").authoritative_changed

    def reject(*args, **kwargs):
        raise ValueError("rejected custody receipt")

    with monkeypatch.context() as patch:
        patch.setattr(service, "settle", reject)
        _refused(app, app.settle_service, "service_handoff_unavailable")
    assert app.settle_service().authoritative_changed
    _refused(app, app.settle_service, "service_handoff_unavailable")
    restored = ServiceApplication.restore(checkpoint_path=path)
    assert service.latest(restored.service_state).state == "settled"
    assert restored.authoritative_digest() == app.authoritative_digest()


def test_oversized_version_is_refused_without_closing_the_session(tmp_path):
    app, terms = _offer(ServiceApplication, tmp_path / "version.json")
    text = f"accept tali service version {'9' * 5000} fingerprint {terms.fingerprint}"
    _refused(app, lambda: execute_service_locality_request(app, text)[1],
             "service_decision_unavailable")
    assert app.respond_service(terms.version, terms.fingerprint).authoritative_changed
