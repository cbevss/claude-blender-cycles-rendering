import json
import math

import pytest

import cycles_core as core
from conftest import ROOT

TEMPLATES = ROOT / "templates"


@pytest.mark.parametrize("threshold,expected", [(0.1, 32), (0.02, 52), (0.01, 64), (0.005, 79), (0.001, 128)])
def test_auto_min_samples_matches_cycles_source(threshold, expected):
    assert core.auto_min_samples(threshold) == expected


def test_auto_threshold_and_resolution():
    assert core.auto_threshold(4096) == 0.001
    assert core.auto_threshold(128) == 1 / 128
    assert core.effective_min_samples(0.0, 0, 128) == core.auto_min_samples(1 / 128)
    assert core.effective_min_samples(0.01, 2, 128) == 4  # manual values are floored at 4


@pytest.mark.parametrize("minimum,expected", [(4, 16), (14, 16), (16, 32), (32, 48), (64, 80), (128, 144)])
def test_first_convergence_check(minimum, expected):
    assert core.first_convergence_check(minimum) == expected


def test_clamp_is_three_times_the_ui_value():
    assert core.clamp_sum_limit(10) == 30
    assert core.clamp_sum_limit(0) == math.inf


def test_sample_extrapolation_follows_inverse_square_root():
    assert core.samples_for_target_error(100, 0.2, 0.1) == 400
    assert core.loglog_slope([16, 64, 256], [0.4, 0.2, 0.1]) == pytest.approx(-0.5)
    with pytest.raises(ValueError):
        core.loglog_slope([16, 16], [1, 1])


@pytest.mark.parametrize("path", sorted(TEMPLATES.glob("preset-*.json")), ids=lambda p: p.stem)
def test_presets_are_valid(path):
    preset = core.load_preset(path)
    assert preset["name"] == path.stem.split("-", 1)[1] == preset["intent"]


def test_final_preset_passes_its_own_audit():
    preset = core.load_preset(TEMPLATES / "preset-final.json")
    snapshot = {**{k: v for k, v in preset.items() if isinstance(v, dict)},
                "scene": {"engine": "CYCLES", "frame_count": 100, "has_transmission": True,
                          "has_transparency": True}}
    assert [f.rule for f in core.audit(snapshot, "final") if f.severity != "info"] == []


@pytest.mark.parametrize("patch,problem", [
    ({"cycles": {"sample": 4}}, "cycles.sample is not a supported setting"),
    ({"cycles": {"samples": 0}}, "cycles.samples must be between"),
    ({"cycles": {"samples": 1.5}}, "whole number"),
    ({"cycles": {"use_denoising": 1}}, "true or false"),
    ({"cycles": {"denoising_quality": "BEST"}}, "must be one of"),
    ({"cyles": {}}, "unknown section"),
    ({"intent": "master"}, "intent must be"),
])
def test_preset_mistakes_are_reported(patch, problem):
    assert any(problem in message for message in core.validate_preset({"intent": "final", **patch}))


def rules(cycles=None, intent="final", **other):
    return {f.rule: f.severity for f in core.audit({"cycles": cycles or {}, **other}, intent)}


def test_audit_adaptive_inert():
    cycles = {"samples": 64, "use_adaptive_sampling": True, "adaptive_threshold": 0.01, "adaptive_min_samples": 0}
    assert "adaptive-inert" in rules(cycles)
    assert "adaptive-inert" not in rules({**cycles, "samples": 1024})


def test_audit_scene_dependent_rules():
    low = {"max_bounces": 12, "transmission_bounces": 2}
    assert "transmission-low" in rules(low, scene={"has_transmission": True})
    assert "transmission-low" not in rules(low, scene={"has_transmission": False})
    assert "static-seed" in rules({"use_animated_seed": False}, scene={"frame_count": 48})
    assert "static-seed" not in rules({"use_animated_seed": False}, scene={"frame_count": 1})


def test_audit_output_and_exposure_rules():
    output = {"file_format": "PNG", "extra_passes": ["z"]}
    assert rules(output=output)["passes-dropped"] == "warning"
    assert rules(output={"file_format": "PNG", "extra_passes": ["lightgroups"]})["passes-dropped"] == "info"
    assert "view-exposure" in rules({"use_adaptive_sampling": True}, view_settings={"exposure": 2.0})
    assert rules(render={"resolution_percentage": 50})["resolution-scale"] == "error"
    assert "resolution-scale" not in rules(render={"resolution_percentage": 50}, intent="preview")


def test_audit_pxr24_damages_cryptomatte():
    output = {"file_format": "OPEN_EXR_MULTILAYER", "exr_codec": "PXR24", "extra_passes": ["cryptomatte_object"]}
    assert rules(output=output)["cryptomatte-pxr24"] == "error"
    assert "cryptomatte-pxr24" not in rules(output={**output, "exr_codec": "ZIP"})


def test_audit_sorts_worst_first_and_empty_snapshot_is_clean():
    findings = core.audit({"render": {"use_border": True}, "cycles": {"sample_clamp_indirect": 0}}, "final")
    assert [f.severity for f in findings] == ["error", "info"]
    assert core.worst_severity(findings) == 2
    assert core.audit({}, "final") == []
    assert core.worst_severity([]) == -1


@pytest.mark.parametrize("path", sorted(TEMPLATES.glob("output-*.json")), ids=lambda p: p.stem)
def test_output_templates_are_valid(path):
    config = json.loads(path.read_text(encoding="utf-8"))
    assert core.validate_output(config) == []


def test_output_mistakes_are_reported():
    bad = {"passes": ["zdepth"], "cryptomatte": ["light"], "cryptomatte_levels": 3,
           "output": {"format": "PNG", "color_depth": "32"}}
    text = " ".join(core.validate_output(bad))
    for fragment in ("unknown pass", "unknown cryptomatte", "cryptomatte_levels", "color_depth", "passes need"):
        assert fragment in text


def test_expected_layers():
    config = {"passes": ["z"], "cryptomatte": ["object"], "cryptomatte_levels": 4}
    assert core.expected_layers(config, ("key",)) == [
        "Combined", "Depth", "CryptoObject00", "CryptoObject01", "Combined_key"]


def test_variants_template_and_validation(tmp_path):
    from noise_benchmark import load_variants

    assert len(load_variants(TEMPLATES / "variants-light-paths.json")) >= 5
    bad = tmp_path / "v.json"
    bad.write_text('[{"label": "x", "set": {"cycles.max_bounce": 2}}]', encoding="utf-8")
    with pytest.raises(ValueError, match="not a supported setting"):
        load_variants(bad)


def test_reached_samples_reads_the_progress_messages():
    from noise_benchmark import reached_samples

    messages = ["Remaining: 00:01.89 | Mem: 3M | Sample 496/2048", "Mem: 3M | Sample 512/2048", "Finished"]
    assert reached_samples(messages, 2048) == 512
    assert reached_samples([], 128) == 128


def test_b44_needs_half_float():
    from cycles_core import validate_output

    config = {"output": {"format": "OPEN_EXR_MULTILAYER", "color_depth": "32", "codec": "B44A"}}
    assert any("half float" in problem for problem in validate_output(config))
    config["output"]["color_depth"] = "16"
    assert validate_output(config) == []


def test_review_and_final_share_light_transport():
    keys = ("max_bounces", "diffuse_bounces", "glossy_bounces", "transmission_bounces", "volume_bounces",
            "transparent_max_bounces", "sample_clamp_direct", "sample_clamp_indirect", "blur_glossy",
            "caustics_reflective", "caustics_refractive", "light_sampling_threshold", "use_fast_gi")
    review, final = (core.load_preset(TEMPLATES / f"preset-{name}.json")["cycles"] for name in ("review", "final"))
    assert {k: review[k] for k in keys} == {k: final[k] for k in keys}


def test_audit_sample_overrides_subset_and_disabled_gpu():
    assert rules(layer_samples={"hero": 32})["layer-samples"] == "warning"
    assert "layer-samples" not in rules({"use_layer_samples": "IGNORE"}, layer_samples={"hero": 32})
    assert rules({"use_sample_subset": True})["sample-subset"] == "error"
    gpu = {"device": "GPU"}
    assert "gpu-unconfigured" in rules(gpu, preferences={"compute_device_type": "OPTIX", "enabled_gpus": 0})
    assert "gpu-unconfigured" not in rules(gpu, preferences={"compute_device_type": "OPTIX", "enabled_gpus": 1})
