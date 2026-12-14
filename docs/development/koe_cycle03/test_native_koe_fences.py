"""KOE native installed boundary checks against #589 a433a44e.
Current calibration fences only; live-state D01–D07 require actual owners.
Run explicitly against the exact candidate with editable install and launcher.
"""
import os
import shutil
import subprocess
import json
from pathlib import Path

import pytest

PIN = "a433a44ef71b72644f26d0fac28dff6042331420"
SELECTED = json.loads((Path(__file__).parent / "cycle04_selected_profiles.json").read_text(encoding="utf-8"))

def play(commands, *flags, ok=True):
    launcher = shutil.which("myravant-play")
    assert launcher, "install exact candidate and expose myravant-play on PATH"
    result = subprocess.run(
        [launcher, "--locality", "native", *map(str, flags)],
        input=commands, encoding="utf-8", capture_output=True, timeout=30,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert (result.returncode == 0) is ok, result.stderr
    return result.stdout if ok else result.stderr

def test_exact_selected_input_parity():
    from astra_runtime import myravant_native_selection as native
    originals = {key: {k: v for k, v in value.items() if k != "status"}
                 for key, value in SELECTED["preserve"]["originals"].items()}
    assert native.ORIGINALS == originals
    assert native.SHEET == SELECTED["preserve"]["originalSheet"]["sha256"]
    assert native.AQ == SELECTED["selected"]["SK01"]["parameters"]
    for name, key in (("N1", "sensing"), ("SUPPLY", "supply"),
                      ("GAIT", "gait"), ("THERMAL", "thermal")):
        assert getattr(native, name) == SELECTED["selected"]["N1"][key]
    assert not any(sheet["extraordinary"] for sheet in native.ORIGINALS.values())

# Distinct attempt/fence per defect, not an assertion of a live terminated
# core, embryo, physiological debit, fitted assay, or remodeled port.
@pytest.mark.parametrize("case,command,probe,expected", [
    ("D01", "power self", "check self", "live core"),
    ("D02", "walk north", "check self", "actor-specific traction"),
    ("D03", "swim forward", "check partner", "Protected reserve"),
    ("D04", "certify pickup from prediction", "calibrate self", "No measured sample"),
    ("D05", "form new actor", "profile self", "[8, 12, 15, 17, 15, 8]"),
    ("D06", "power Veyran", "check shared sense", "No charge"),
    ("D07", "remodel new port", "profile self", "[8, 12, 15, 17, 15, 8]"),
], ids=[f"D{i:02d}-current-fence" for i in range(1,8)])
def test_installed_negative_fences(tmp_path, case, command, probe, expected):
    path = tmp_path / "native.json"
    # seed 3: Senn self and Ilen partner; N1 out-of-range V, AQ protected.
    # For D01/02 use seed 1: Senn self, valid hypothetical envelope,
    # but actual live core/support remains unavailable.
    seed = "1" if case in ("D01", "D02") else "3"
    flags = ("--native-player", "Ilen", "--native-seed", seed)
    play("profile self\nprofile partner\nsave\n", *flags, "--checkpoint", path)
    before = path.read_bytes()
    output = play(command + "\n" + probe + "\n", *flags, "--load", path)
    assert "supports profile and calibration checks only" in output
    assert expected in output
    assert path.read_bytes() == before
    restored = play("profile self\nprofile partner\n", *flags, "--load", path)
    assert "[8, 12, 15, 17, 15, 8]" in restored
    assert "[18, 14, 10, 9, 16, 8]" in restored
    assert path.read_bytes() == before

def test_no_unadmitted_veyran_actor():
    error = play("", "--native-player", "Veyran", ok=False)
    assert "invalid choice" in error
