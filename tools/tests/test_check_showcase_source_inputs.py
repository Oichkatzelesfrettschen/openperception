"""Tests for sibling-repo showcase source input validation."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from showcase_physics_views import validate_showcase_source_inputs


def test_validate_showcase_source_inputs_accepts_readable_inputs(
    monkeypatch, tmp_path
) -> None:
    image_path = tmp_path / "source.png"
    Image.new("RGB", (16, 16), "#112233").save(image_path)
    json_path = tmp_path / "data.json"
    json_path.write_text(
        '{"arrays": {"real_time_s": [0.0], "detector_strain_whitened_visual": [1.0]}}',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "showcase_physics_views.iter_showcase_source_inputs",
        lambda: [
            {
                "id": "gw_chirp",
                "path": image_path,
                "kind": "image",
                "role": "source_view",
            },
            {
                "id": "gw_chirp",
                "path": json_path,
                "kind": "json",
                "role": "animation_data",
            },
        ],
    )

    assert validate_showcase_source_inputs() == []


def test_validate_showcase_source_inputs_rejects_missing_or_broken_inputs(
    monkeypatch, tmp_path
) -> None:
    broken_path = tmp_path / "broken.png"
    broken_path.write_text("not an image", encoding="utf-8")
    missing_path = tmp_path / "missing.json"
    monkeypatch.setattr(
        "showcase_physics_views.iter_showcase_source_inputs",
        lambda: [
            {
                "id": "gw_chirp",
                "path": broken_path,
                "kind": "image",
                "role": "source_view",
            },
            {
                "id": "gw_chirp",
                "path": missing_path,
                "kind": "json",
                "role": "animation_data",
            },
        ],
    )

    errors = validate_showcase_source_inputs()

    assert len(errors) == 2
    assert "unreadable image" in errors[0]
    assert "missing animation_data" in errors[1]


def _two_repo_inputs(present: Path, absent: Path) -> list[dict[str, object]]:
    return [
        {
            "id": "gw_chirp",
            "source_repo": "present-repo",
            "source_root": present,
            "path": present / "missing.png",
            "kind": "image",
            "role": "source_view",
        },
        {
            "id": "blackhole_lensing",
            "source_repo": "absent-repo",
            "source_root": absent,
            "path": absent / "frame.png",
            "kind": "image",
            "role": "animation_frame",
        },
    ]


def test_absent_sibling_checkout_is_skipped_and_present_one_still_checked(
    monkeypatch, tmp_path
) -> None:
    present = tmp_path / "present-repo"
    present.mkdir()
    absent = tmp_path / "absent-repo"
    monkeypatch.setattr(
        "showcase_physics_views.iter_showcase_source_inputs",
        lambda: _two_repo_inputs(present, absent),
    )

    from showcase_physics_views import absent_showcase_source_repos

    assert absent_showcase_source_repos() == {"absent-repo": absent}
    errors = validate_showcase_source_inputs(skip_absent_repos=True)
    assert errors == [f"gw_chirp missing source_view: {present / 'missing.png'}"]
    strict = validate_showcase_source_inputs()
    assert len(strict) == 2


def _run_wrapper(monkeypatch, capsys, inputs, *extra: str) -> tuple[int, str]:
    import check_showcase_source_inputs

    monkeypatch.setattr(
        "showcase_physics_views.iter_showcase_source_inputs", lambda: inputs
    )
    monkeypatch.setattr(sys, "argv", ["check_showcase_source_inputs.py", *extra])
    code = check_showcase_source_inputs.main()
    return code, capsys.readouterr().out


def test_check_wrapper_skips_absent_and_fails_present_missing(
    monkeypatch, tmp_path, capsys
) -> None:
    present = tmp_path / "present-repo"
    present.mkdir()
    absent = tmp_path / "absent-repo"

    code, out = _run_wrapper(
        monkeypatch, capsys, _two_repo_inputs(present, absent), "--json"
    )

    payload = json.loads(out)
    assert code == 1
    assert payload["ok"] is False
    assert payload["errors"] == [
        f"gw_chirp missing source_view: {present / 'missing.png'}"
    ]
    assert payload["skipped"] == [
        f"absent-repo checkout absent at {absent}; "
        "set OPENPERCEPTION_SIBLING_ROOT to the directory that holds it"
    ]


def test_check_wrapper_passes_with_skips_when_every_checkout_is_absent(
    monkeypatch, tmp_path, capsys
) -> None:
    inputs = _two_repo_inputs(tmp_path / "absent-a", tmp_path / "absent-repo")

    code, out = _run_wrapper(monkeypatch, capsys, inputs)

    assert code == 0
    assert out.count("Showcase source input check skipped: ") == 2
    assert "passed with 2 skipped" in out


@pytest.mark.parametrize("use_env", [True, False])
def test_sibling_root_comes_from_env_or_checkout_parent(
    tmp_path, use_env: bool
) -> None:
    tools_dir = Path(__file__).resolve().parents[1]
    env = {k: v for k, v in os.environ.items() if k != "OPENPERCEPTION_SIBLING_ROOT"}
    if use_env:
        env["OPENPERCEPTION_SIBLING_ROOT"] = str(tmp_path)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import showcase_physics_views as s; "
            "print(s.COMPACT_COMMON); print(s.BLACKHOLE)",
        ],
        cwd=tools_dir,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    root = tmp_path if use_env else tools_dir.parents[1]
    assert result.stdout.splitlines() == [
        str(root / "compact-common"),
        str(root / "Blackhole"),
    ]
