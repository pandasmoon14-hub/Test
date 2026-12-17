"""Authoritative test manifest for the runtime domain package.

This module is test infrastructure only. It records the exact runtime-domain
package surface accepted by package guardrails. It grants no runtime authority
and must never be imported by ``src/astra_runtime``.
"""

from __future__ import annotations

from pathlib import Path


AUTHORIZED_RUNTIME_DOMAIN_FILES = frozenset(
    {
        "__init__.py",
        "_deterministic_transition_support.py",
        "action_legality.py",
        "persistent_world_component_checkpoint.py",
        "persistent_world_follow_intent.py",
        "persistent_world_logical_time.py",
        "persistent_world_native_competency.py",  # DEC638 scoped acquisition commitment.
        "persistent_world_native_b0.py",  # DEC638 bounded stock writer
        "persistent_world_native_source_development.py",  # DEC593 F1 bounded AFQR16 procedure.
        "persistent_world_native_conditioning.py",  # DEC636 grouped conditioning
        "native_shared_sense.py",  # DEC599 read-only domain qualification
        "native_shared_sense_acquisition.py",  # DEC636 read-only evidence joins
        "persistent_world_runtime_composition.py",
        "persistent_world_vsm14_checkpoint.py",
        "persistent_world_world_advancement.py",
        "action_legality_gate_integration_skeleton.py",
        "action_legality_service_interface_contract_skeleton.py",
        "action_legality_skeleton.py",
        "command_kind_routing_skeleton.py",
        "command_lifecycle.py",
        "context_packet_compiler.py",
        "event_commitment.py",
        "model_boundary_evaluation.py",
        "object_lever_event_commit_state_delta_path.py",
        "object_lever_interaction_legality_reader.py",
        "object_lever_replay_audit_check.py",
        "object_lever_transaction_preview_bridge.py",
        "projection_visibility_adapter_v0_1.py",
        "persistent_world_actor_object_handoff.py",
        "persistent_world_entity_location_representation.py",
        "persistent_world_movement_integration.py",
        "persistent_world_material.py",  # Owner-approved #542, bounded existing owners.
        "persistent_world_water_cleaning.py",  # Owner-approved #544, RT-010 material conditions.
        "persistent_world_timed_environment.py",  # Owner-approved #546, AFQR-17 process/RT-010 handoffs.
        "persistent_world_continuing_work.py",  # Owner-approved #546, bounded AFQR-03 intentions.
        "persistent_world_actor_participation.py",  # Owner-approved #548, AFQR-11/12 participation.
        "persistent_world_actor_evidence.py",  # Owner-approved #548, AFQR-10 evidence.
        "persistent_world_local_checkpoint_restore.py",
        "persistent_world_object_custody_transfer.py",
        "persistent_world_object_displacement.py",
        "persistent_world_object_open_close.py",
        "persistent_world_object_lit_state.py",
        "persistent_world_object_storage_transfer.py",
        "read_only_vertical_slice_state_owner_facade.py",
        "resource_consequence_math.py",
        "scene_command_execution_skeleton.py",
        "state_owner_interface_contract_skeleton.py",
        "state_projection.py",
        "state_store.py",
        "tiny_vertical_slice.py",
        "transaction_lifecycle.py",
        "transaction_preview_packet_bridge_skeleton.py",
        "validation_integration.py",
        "validation_integration_bridge_skeleton.py",
    }
)

# Historical guardrails that inspect raw directory entries also see this
# generated cache directory after Python imports the package.
AUTHORIZED_RUNTIME_DOMAIN_ENTRIES = frozenset(
    {*AUTHORIZED_RUNTIME_DOMAIN_FILES, "__pycache__"}
)


def runtime_domain_files(repo_root: Path) -> frozenset[str]:
    """Return ordinary files currently present in ``astra_runtime.domain``."""

    domain_dir = repo_root / "src" / "astra_runtime" / "domain"
    return frozenset(path.name for path in domain_dir.iterdir() if path.is_file())


def runtime_domain_entries(repo_root: Path) -> frozenset[str]:
    """Return all current entries in ``astra_runtime.domain``."""

    domain_dir = repo_root / "src" / "astra_runtime" / "domain"
    return frozenset(path.name for path in domain_dir.iterdir())


def unauthorized_runtime_domain_files(repo_root: Path) -> frozenset[str]:
    return runtime_domain_files(repo_root) - AUTHORIZED_RUNTIME_DOMAIN_FILES


def missing_runtime_domain_files(repo_root: Path) -> frozenset[str]:
    return AUTHORIZED_RUNTIME_DOMAIN_FILES - runtime_domain_files(repo_root)
