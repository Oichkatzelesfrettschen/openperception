"""Tests for generated physics showcase views."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import blender_palette_showcase_scene as scene
import showcase_physics_views as spv


def test_build_showcase_physics_views_writes_expected_panels(
    monkeypatch, tmp_path
) -> None:
    def _fake_builder(spec, output_dir):
        output_path = output_dir / f"{spec['id']}.png"
        Image.new("RGB", (32, 32), "#112233").save(output_path)
        return {
            "panel_texture": str(output_path),
            "source_path": str(spec["source_path"]),
        }

    def _fake_animation_builder(spec, output_dir):
        output_path = output_dir / f"{spec['id']}.gif"
        Image.new("RGB", (32, 32), "#221133").save(output_path)
        return {
            "animation_path": str(output_path),
            "animation_basis": str(
                spec.get("data_path")
                or spec.get("contact_sheet_path")
                or spec["source_path"]
            ),
            "frame_count": 4,
        }

    monkeypatch.setattr(
        spv,
        "PANEL_BUILDERS",
        {
            "gw_chirp": _fake_builder,
            "neutrino_cooling": _fake_builder,
            "blackhole_lensing": _fake_builder,
        },
    )
    monkeypatch.setattr(
        spv,
        "ANIMATION_BUILDERS",
        {
            "gw_chirp": _fake_animation_builder,
            "neutrino_cooling": _fake_animation_builder,
        },
    )

    manifest = spv.build_showcase_physics_views(tmp_path)
    animated = spv.build_showcase_animated_views(tmp_path / "animated")

    assert (
        manifest["concept"]
        == "real physics use cases turned into real accessible and animated views showcase"
    )
    assert [entry["id"] for entry in manifest["views"]] == [
        "gw_chirp",
        "neutrino_cooling",
        "blackhole_lensing",
    ]
    for entry in manifest["views"]:
        assert spv.resolve_portable_path(entry["panel_texture"]).exists()
    assert (tmp_path / spv.MANIFEST_NAME).exists()
    assert [entry["id"] for entry in animated["views"]] == [
        "gw_chirp",
        "neutrino_cooling",
    ]
    for entry in animated["views"]:
        assert spv.resolve_portable_path(entry["animation_path"]).exists()
    assert (tmp_path / "animated" / spv.ANIMATED_MANIFEST_NAME).exists()


PATH_KEYS = {
    "animated_artifact",
    "animation_basis",
    "animation_path",
    "generated_dir",
    "panel_texture",
    "real_source_path",
    "repo_stats_source",
    "source",
    "source_path",
}

GENERATED_PREFIX = "artifacts/blender_showcase/generated"


def _recorded_paths(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key in PATH_KEYS:
                yield from value if isinstance(value, list) else [value]
            else:
                yield from _recorded_paths(value)
    elif isinstance(node, list):
        for item in node:
            yield from _recorded_paths(item)


def test_portable_path_forms(monkeypatch, tmp_path) -> None:
    repo = tmp_path / "siblings" / "openperception"
    monkeypatch.setattr(spv, "REPO_ROOT", repo)
    monkeypatch.setattr(spv, "SIBLING_ROOT", tmp_path / "siblings")
    inside = repo / "artifacts" / "panel.png"
    sibling = tmp_path / "siblings" / "Blackhole" / "frame.png"
    outside = tmp_path / "elsewhere" / "frame.png"
    assert spv.portable_path(inside) == "artifacts/panel.png"
    assert (
        spv.portable_path(sibling) == "$OPENPERCEPTION_SIBLING_ROOT/Blackhole/frame.png"
    )
    assert spv.portable_path(outside) == str(outside)
    for path in (inside, sibling, outside):
        assert spv.resolve_portable_path(spv.portable_path(path)) == path
    assert spv.portable_path(tmp_path / "siblings") == "$OPENPERCEPTION_SIBLING_ROOT"
    assert spv.resolve_portable_path("$OPENPERCEPTION_SIBLING_ROOT") == (
        tmp_path / "siblings"
    )
    assert spv.portable_path(repo / "artifacts" / ".." / "tokens") == "tokens"
    (repo / "artifacts").mkdir(parents=True)
    monkeypatch.chdir(repo / "artifacts")
    assert spv.portable_path(Path("panel.png")) == "artifacts/panel.png"
    link = tmp_path / "link"
    link.symlink_to(repo)
    assert spv.portable_path(link / "artifacts" / "panel.png") == "artifacts/panel.png"


def test_committed_showcase_manifests_record_portable_paths() -> None:
    root = Path(__file__).resolve().parents[2] / "artifacts" / "blender_showcase"
    for name in (
        "openperception_palette_showcase_spec.json",
        "animated/animated_views_manifest.json",
    ):
        recorded = list(
            _recorded_paths(json.loads((root / name).read_text(encoding="utf-8")))
        )
        assert recorded, name
        for value in recorded:
            assert not Path(value).is_absolute(), (name, value)
            assert spv.portable_path(spv.resolve_portable_path(value)) == value
            if value.startswith(spv.SIBLING_PREFIX + "/"):
                sibling = value[len(spv.SIBLING_PREFIX) + 1 :].split("/")[0]
                assert sibling in spv.SOURCE_ROOTS, (name, value)
            elif value != GENERATED_PREFIX and not value.startswith(
                GENERATED_PREFIX + "/"
            ):
                # Panels under generated/ are build outputs the repository ignores.
                assert (spv.REPO_ROOT / value).exists(), (name, value)


def test_blender_loader_anchors_relative_paths_on_repo_root() -> None:
    loaded = []

    class _Images(list):
        def load(self, path, check_existing):
            loaded.append(path)
            return path

    class _Bpy:
        class data:
            images = _Images()

    scene._load_image(_Bpy, "artifacts/blender_showcase/generated/panel.png")
    assert loaded == [
        str(
            (
                scene.REPO_ROOT / "artifacts/blender_showcase/generated/panel.png"
            ).resolve()
        )
    ]
