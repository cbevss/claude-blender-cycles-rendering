import struct

import numpy as np
import pytest

import exr_info
import noise_metrics as metrics


def attribute(name, kind, value):
    return name.encode() + b"\0" + kind.encode() + b"\0" + struct.pack("<i", len(value)) + value


def header(part_name, channels, compression=3, size=(64, 36)):
    chlist = b"".join(n.encode() + b"\0" + struct.pack("<iB3xii", t, 0, 1, 1) for n, t in channels) + b"\0"
    data = attribute("channels", "chlist", chlist)
    data += attribute("compression", "compression", bytes([compression]))
    data += attribute("dataWindow", "box2i", struct.pack("<4i", 0, 0, size[0] - 1, size[1] - 1))
    if part_name:
        data += attribute("name", "string", part_name.encode())
    return data + b"\0"


def test_multipart_header_round_trip(tmp_path):
    path = tmp_path / "multi.exr"
    path.write_bytes(struct.pack("<ii", exr_info.MAGIC, 2 | exr_info.MULTIPART_FLAG)
                     + header("ViewLayer.Combined", [("ViewLayer.Combined.R", 1)])
                     + header("ViewLayer.Depth", [("ViewLayer.Depth.Z", 2)], compression=0) + b"\0")
    parts = exr_info.read_header(path)
    assert [(p["name"], p["compression"], p["width"], p["height"]) for p in parts] == [
        ("ViewLayer.Combined", "ZIP", 64, 36), ("ViewLayer.Depth", "NONE", 64, 36)]
    assert parts[1]["channels"] == [{"name": "ViewLayer.Depth.Z", "type": "float"}]
    assert exr_info.missing_layers(parts, ["Combined", "ViewLayer.Depth", "Normal"]) == ["Normal"]
    assert exr_info.main([str(path), "--require", "Combined,Depth"]) == 0
    assert exr_info.main([str(path), "--require", "Mist"]) == 1


def test_single_part_and_bad_files(tmp_path):
    path = tmp_path / "single.exr"
    path.write_bytes(struct.pack("<ii", exr_info.MAGIC, 2) + header("", [("R", 1), ("G", 1)]))
    assert [c["name"] for c in exr_info.read_header(path)[0]["channels"]] == ["R", "G"]
    bad = tmp_path / "bad.exr"
    bad.write_bytes(b"not an exr file")
    assert exr_info.main([str(bad)]) == 2
    bad.write_bytes(struct.pack("<ii", exr_info.MAGIC, 2) + b"channels\0")
    assert exr_info.main([str(bad)]) == 2


def test_view_layer_names_may_contain_dots():
    names = ["ViewLayer.Combined", "ViewLayer.Depth", "ViewLayer.001.Combined", "ViewLayer.001.Depth", "R"]
    split = exr_info.split_view_layers(names)
    assert split["ViewLayer.Depth"] == ("ViewLayer", "Depth")
    assert split["ViewLayer.001.Depth"] == ("ViewLayer.001", "Depth")
    assert split["R"] == ("", "R")
    assert exr_info.split_view_layers(["Layer.Depth"])["Layer.Depth"] == ("Layer", "Depth")


def flat(value, shape=(4, 5, 3)):
    return np.full(shape, value, dtype=np.float32)


def test_error_metrics_known_answers():
    assert metrics.rel_rmse(flat(0.5), flat(0.5)) == 0
    assert metrics.rel_rmse(flat(0.4), flat(0.3), epsilon=0.01) == pytest.approx(0.1 / np.sqrt(0.1), rel=1e-5)
    assert metrics.psnr_srgb(flat(1.0), flat(0.0)) == pytest.approx(0.0)
    assert metrics.psnr_srgb(flat(2.0), flat(5.0)) == float("inf")  # both clip to white
    assert metrics.energy_ratio(flat(0.25), flat(0.5)) == pytest.approx(0.5)
    assert float(metrics.srgb_encode(0.18)) == pytest.approx(0.4614, abs=1e-4)
    with pytest.raises(ValueError):
        metrics.rel_rmse(flat(1), flat(1, (2, 2, 3)))


def test_outliers_are_trimmed_and_counted():
    reference = flat(0.5, (40, 50, 3))
    image = reference.copy()
    image[3, 7] = 500.0  # one firefly in 2000 pixels
    assert metrics.rel_rmse(image, reference, trim=0.001) == 0
    assert metrics.rel_rmse(image, reference, trim=0) > 10
    assert metrics.outlier_pixels(image, reference) == 1
    assert metrics.outlier_pixels(reference, reference) == 0


def test_rebuild_beauty_formula():
    passes = {name: flat(value) for name, value in {
        "Diffuse Color": 0.5, "Diffuse Direct": 1.0, "Diffuse Indirect": 0.2,
        "Glossy Color": 0.1, "Glossy Direct": 2.0, "Glossy Indirect": 1.0,
        "Volume Direct": 0.03, "Emission": 0.04, "Environment": 0.05}.items()}
    assert metrics.rebuild_beauty(passes)[0, 0, 0] == pytest.approx(0.5 * 1.2 + 0.1 * 3.0 + 0.12)
    del passes["Glossy Color"]
    with pytest.raises(ValueError, match="Glossy"):
        metrics.rebuild_beauty(passes)


def test_verify_report():
    from verify_passes import verify

    beauty = flat(0.6)
    layers = {"Combined": flat(0.9), "Noisy Image": beauty, "Diffuse Color": flat(0.5),
              "Diffuse Direct": flat(1.0), "Diffuse Indirect": flat(0.2), "Combined_a": flat(0.2),
              "Combined_b": flat(0.4)}
    report = verify(layers, 0.01)
    assert report["passed"] and report["target"] == "Noisy Image"
    assert report["denoised_combined_vs_light_passes"]["mean_abs_relative"] > 0.3
    layers["Combined_b"] = flat(0.1)
    assert not verify(layers, 0.01)["passed"]
    assert not verify({"Combined": beauty}, 0.01)["passed"]  # nothing to check is not a pass


def test_contact_sheet(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    import contact_sheet

    for name in ("a", "b", "c"):
        Image.new("RGB", (40, 20), (200, 10, 10)).save(tmp_path / f"{name}.png")
    out = tmp_path / "sheet.png"
    items = [f"--item={n}={tmp_path / (n + '.png')}" for n in "abc"]
    assert contact_sheet.main([*items, "--columns", "2", "--crop", "0,0,10,10", "--scale", "4",
                               "--out", str(out)]) == 0
    assert Image.open(out).size == contact_sheet.grid_size(3, 2, (40, 40), 26, 6) == (86, 138)
    assert contact_sheet.main([*items, "--crop", "35,0,10,10", "--out", str(out)]) == 2
