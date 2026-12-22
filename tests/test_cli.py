import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import ROOT

SCRIPTS = ["apply_preset", "audit_settings", "configure_passes", "noise_benchmark", "verify_passes",
           "exr_info", "contact_sheet", "plot_benchmark"]
BLENDER = os.environ.get("BLENDER") or shutil.which("blender")


def run(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, cwd=ROOT)


@pytest.mark.parametrize("script", SCRIPTS)
def test_help(script):
    done = run(f"scripts/{script}.py", "--help")
    assert done.returncode == 0, done.stderr
    assert "usage:" in done.stdout


def test_audit_a_saved_snapshot(tmp_path):
    snapshot = tmp_path / "settings.json"
    snapshot.write_text(json.dumps({"render": {"resolution_percentage": 50}}), encoding="utf-8")
    done = run("scripts/audit_settings.py", "--settings", str(snapshot), "--json")
    assert done.returncode == 1
    assert json.loads(done.stdout)["findings"][0]["rule"] == "resolution-scale"
    assert run("scripts/audit_settings.py", "--settings", str(snapshot), "--intent", "preview").returncode == 0


def test_bad_arguments_exit_2(tmp_path):
    assert run("scripts/audit_settings.py").returncode == 2
    assert run("scripts/apply_preset.py", "--preset", str(tmp_path / "none.json")).returncode == 2
    assert run("scripts/apply_preset.py", "--preset", "templates/preset-final.json",
               "--set", "cycles.sampels=4").returncode == 2
    assert run("scripts/exr_info.py", str(tmp_path / "none.exr")).returncode == 2


@pytest.mark.skipif(BLENDER is None, reason="Blender not on PATH and BLENDER not set")
def test_apply_preset_and_audit_in_blender(tmp_path):
    # BLENDER may also name a Python wrapper that starts Blender in the background itself.
    wrapped = BLENDER.endswith(".py")
    command = [sys.executable, BLENDER] if wrapped else [BLENDER, "-b", "-t", "4"]
    environment = {key: value for key, value in os.environ.items() if not (wrapped and key == "BLENDER")}

    def blender(*args):
        return subprocess.run([*command, *args], capture_output=True, text=True, cwd=ROOT, env=environment,
                              timeout=3600)

    blend, saved, snapshot = tmp_path / "demo.blend", tmp_path / "final.blend", tmp_path / "s.json"
    done = blender("--python-exit-code", "1", "--python", "examples/demo_scene.py", "--", "--out", str(blend))
    assert done.returncode == 0, done.stdout
    done = blender(str(blend), "--python-exit-code", "1", "--python", "scripts/apply_preset.py", "--",
                   "--preset", "templates/preset-final.json", "--save", str(saved))
    assert done.returncode == 0, done.stdout + done.stderr
    done = blender(str(saved), "--python-exit-code", "1", "--python", "scripts/audit_settings.py", "--",
                   "--dump", str(snapshot), "--fail-on", "error")
    assert done.returncode == 0, done.stdout
    data = json.loads(snapshot.read_text(encoding="utf-8"))
    assert data["cycles"]["samples"] == 2048
    assert data["scene"]["has_transmission"] is True
