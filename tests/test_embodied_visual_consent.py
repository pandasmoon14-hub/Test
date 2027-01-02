"""Explicit player consent is scoped, revocable and replayed from prior roots."""
from copy import copy
from dataclasses import replace
from fractions import Fraction

import pytest

from astra_runtime.domain.persistent_world_actor_participation import (
    VisualConsentHistory, restore_visual_consent, serialize_visual_consent,
    stage_player_visual_consent, visual_consent_digest,
)
from astra_runtime.kernel.command_envelope import create_command_envelope
from tests.test_embodied_shared_visual import setup, tick


def command(actor, peer, boundary, name, op, grant=None, link="astra:link:one"):
    return create_command_envelope("astra:command:" + name, "shared_visual_consent", actor,
        {"operation": op, "peer": peer, "link": link, "boundary": boundary, "grant": grant})


def stage(app, history, cmd):
    return stage_player_visual_consent(app=app, history=history, command=cmd,
        expected_world_digest=app.authoritative_digest(),
        expected_history_digest=visual_consent_digest(history))


def test_explicit_scoped_grant_withdrawal_and_replay():
    app, _, _, _, inputs, boundary, _ = setup()
    actor, peer = inputs.receiver, inputs.source
    initial = copy(app)
    grant_cmd = command(actor, peer, boundary, "grant", "grant")
    history, grant, retry = stage(app, VisualConsentHistory(), grant_cmd)
    assert not retry
    view = history.consent(grant.receipt, campaign=inputs.campaign, link="astra:link:one")
    assert (view.actor, view.peer, view.start, view.withdrawn) == (actor, peer, Fraction(8), None)
    assert history.consent(grant.receipt, campaign=inputs.campaign, link="astra:link:other") is None
    same, _, retry = stage(app, history, grant_cmd)
    assert retry and same == history
    with pytest.raises(ValueError, match="already active"):
        stage(app, history, command(actor, peer, boundary, "duplicate", "grant"))
    with pytest.raises(ValueError, match="controlled actor"):
        stage(app, history, command(peer, actor, boundary, "foreign", "grant"))
    with pytest.raises(ValueError, match="matching active"):
        stage(app, history, command(actor, peer, boundary, "wrong", "withdraw", grant.receipt,
                                    "astra:link:other"))
    later = tick(app, actor, "withdraw", 1)
    after = copy(app)
    withdraw_cmd = command(actor, peer, later, "withdraw", "withdraw", grant.receipt)
    history, withdrawal, _ = stage(app, history, withdraw_cmd)
    view = history.consent(grant.receipt, campaign=inputs.campaign, link="astra:link:one")
    assert view.withdrawn == Fraction(9)
    restored = restore_visual_consent(serialize_visual_consent(history),
        app_at={"astra:command:grant": initial, "astra:command:withdraw": after}.__getitem__)
    assert restored == history
    damaged = serialize_visual_consent(history)
    damaged["decisions"][0]["at"] = [900, 1]
    with pytest.raises(ValueError, match="does not reproduce"):
        restore_visual_consent(damaged, app_at={
            "astra:command:grant": initial, "astra:command:withdraw": after}.__getitem__)
    with pytest.raises(ValueError, match="matching active"):
        stage(app, history, replace(withdraw_cmd, command_id="astra:command:again"))


def test_stale_world_or_history_and_foreign_peer_refuse():
    app, _, _, _, inputs, boundary, _ = setup()
    cmd = command(inputs.receiver, inputs.source, boundary, "grant", "grant")
    with pytest.raises(ValueError, match="stale visual"):
        stage_player_visual_consent(app=app, history=VisualConsentHistory(), command=cmd,
            expected_world_digest="bad", expected_history_digest="bad")
    with pytest.raises(ValueError, match="stale consent"):
        stage_player_visual_consent(app=app, history=VisualConsentHistory(), command=cmd,
            expected_world_digest=app.authoritative_digest(), expected_history_digest="bad")
    with pytest.raises(ValueError, match="invalid scoped"):
        stage(app, VisualConsentHistory(), command(inputs.receiver, "astra:entity:missing",
                                                   boundary, "missing", "grant"))


def test_player_consent_drives_paid_link_and_withdrawal():
    from fractions import Fraction as F
    from astra_runtime.domain.native_shared_sense import CloseLink, OpenLink, SenseHistory, stage_close, stage_open
    app, _, stock, owners, inputs, boundary, _ = setup()
    link = "astra:link:next"
    grant_cmd = command(inputs.receiver, inputs.source, boundary, "grant-next", "grant", link=link)
    consent, grant, _ = stage(app, VisualConsentHistory(), grant_cmd)
    inputs = replace(inputs, link=link, receiver_consent=grant.receipt)
    owners.c = replace(owners.c, end=F(20))
    next_boundary = tick(app, inputs.receiver, "next-open", 4)
    owners.m = replace(owners.m, at=F(12))
    owners.k = replace(owners.k, occupied=())

    class ScopedOwners:
        def __getattr__(self, name):
            return getattr(owners, name)

        def consent(self, receipt):
            if receipt == grant.receipt:
                return consent.consent(receipt, campaign=inputs.campaign, link=link)
            return owners.consent(receipt)

    from tests.test_embodied_shared_visual import StockAuthority
    binding = app.runtime_state.native_conditioning[0].stock.admission.binding
    opening = OpenLink("astra:command:next-open", "astra:coverage:next", "astra:attempt:next",
                       next_boundary, inputs, F(8))
    links, paid, _, _ = stage_open(history=SenseHistory(), stock=stock, event=opening,
        clock=app.runtime_state.logical_time_state, owners=ScopedOwners(),
        stock_authority=StockAuthority(binding))
    assert paid.reserve == (6, 1)
    withdrawn = tick(app, inputs.receiver, "next-withdraw", 1)
    consent, _, _ = stage(app, consent, command(inputs.receiver, inputs.source, withdrawn,
        "withdraw-next", "withdraw", grant.receipt, link))
    close = CloseLink("astra:command:next-close", withdrawn, opening.coverage, "withdrawal")
    links, record, _ = stage_close(history=links, stock=paid, event=close,
        clock=app.runtime_state.logical_time_state, owners=ScopedOwners())
    assert record.claim.release and paid.reserve == (6, 1)
