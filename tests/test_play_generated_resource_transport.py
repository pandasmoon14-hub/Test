"""GWC functional transport evidence: existing #565/#544/#546 owners only.

No new fixture, rate, biological law, clock or production writer. The generated
drying family already binds these actual resource and custody participants.
"""
from astra_runtime.domain.persistent_world_material import placement
from astra_runtime.domain.persistent_world_water_cleaning import total_water, total_residue
from astra_runtime.myravant_generated_locality import (
    LocalityRecipe, build_generated_locality, create_generated_locality_fixture,
)
import pytest


def changed(result):
    assert result.authoritative_changed and result.failure_class is None, result.message
    assert result.receipt_id
    return result.receipt_id


def stock(app, compartment, name):
    return dict(getattr(app.water_state, compartment))[app.fixture.resolve_object_reference(name)]


def totals(app):
    return (
        total_water(app.water_state) + sum(dict(app.environment_state.evaporated).values()),
        total_residue(app.water_state) + sum(dict(app.environment_state.deposits).values()),
    )


def held(app, name):
    relation = placement(app.state.representation, app.fixture.resolve_object_reference(name))
    assert (relation.relation_type, relation.object_entity_id) == (
        "carried_by", app.fixture.player_entity_id)


@pytest.mark.parametrize("seed,scale", [(0, 1), (1, 2)])
def test_generated_resource_transport_material_recovery_replay(seed, scale, tmp_path):
    recipe = LocalityRecipe("drying", seed, scale_level=scale)
    path = tmp_path / "campaign.json"
    app, prehistory = build_generated_locality(recipe, path)
    initial = totals(app)
    root = app.fixture.provenance.initial_state_digest
    ids = {name: app.fixture.resolve_object_reference(name)
           for name in ("basin", "cloth", "brush", "wing 1 panel", "tray")}
    receipts = []
    def step(result):
        receipts.append(changed(result))
        assert totals(app) == initial

    # All material is actually acquired from the declared root. A remote
    # operation cannot substitute for bringing the finite stock to its receiver.
    before = app.authoritative_digest()
    result = app.water("soak", "basin", "cloth")
    assert not result.authoritative_changed and result.failure_class
    assert app.authoritative_digest() == before
    step(app.move("east"))
    for name in ("basin", "cloth", "brush"):
        step(app.pickup(name))
        held(app, name)
    assert stock(app, "water", "basin") == 3
    step(app.move("east"))  # connected Work Annex 1
    for name in ("basin", "cloth", "brush"):
        held(app, name)
    assert stock(app, "water", "basin") == 3
    assert stock(app, "water", "cloth") < 2
    step(app.water("soak", "basin", "cloth"))
    assert stock(app, "water", "basin") == 2
    step(app.water("scrub", "wing 1 panel", "brush"))
    assert stock(app, "adhered", "wing 1 panel") == 1
    assert stock(app, "adhered", "brush") == 2
    before = app.authoritative_digest()
    denied = app.water("collect", "brush", "tray")
    assert denied.failure_class and not denied.authoritative_changed
    assert app.authoritative_digest() == before

    # Restore in the annex with the delivered resource and captured residue.
    prefix = app.journal
    app = recipe.application_type.restore(
        fixture=create_generated_locality_fixture(recipe), checkpoint_path=path)
    assert app.authoritative_digest() == before
    assert app.journal == prefix and totals(app) == initial
    for name in ("basin", "cloth", "brush"):
        held(app, name)
    for direction in ("west", "west", "west"):
        step(app.move(direction))
    step(app.water("collect", "brush", "tray"))
    assert stock(app, "adhered", "tray") == 2
    assert stock(app, "adhered", "brush") == 0
    assert stock(app, "water", "basin") == 2
    step(app.drop("basin"))
    before = app.authoritative_digest()
    denied = app.water("collect", "brush", "tray")
    assert denied.failure_class and not denied.authoritative_changed
    assert app.authoritative_digest() == before
    final = recipe.application_type.restore(
        fixture=create_generated_locality_fixture(recipe), checkpoint_path=path)
    assert final.authoritative_digest() == before
    assert final.journal == app.journal and final.journal[:len(prefix)] == prefix
    assert totals(final) == initial
    assert final.fixture.provenance.initial_state_digest == root
    assert {name: final.fixture.resolve_object_reference(name) for name in ids} == ids
    assert len(receipts) == len(set(receipts))
    assert not set(receipts) & {receipt for _, receipt in prehistory}


def test_generated_resource_configurations_distinct():
    a = create_generated_locality_fixture(LocalityRecipe("drying", 0, scale_level=1))
    b = create_generated_locality_fixture(LocalityRecipe("drying", 1, scale_level=2))
    assert a.campaign_id != b.campaign_id
    assert len(a.place_presentations) != len(b.place_presentations)
    # Situated identity differs by seed; scale is an independently bound root.
    assert a.resolve_object_reference("basin") != b.resolve_object_reference("basin")
    assert a.environment_profile != b.environment_profile
