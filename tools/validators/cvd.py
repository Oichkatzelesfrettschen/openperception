"""
CVD gate (GATE-003) - Color Vision Deficiency separation check.

WHY: VALIDATORS_FRAMEWORK.md specifies GATE-003 checks whether semantic colors
     remain distinguishable after CVD simulation. This refactors separation_check.py
     into the gate pattern so it integrates with the validation pipeline.
"""

from __future__ import annotations

import functools
import json
import math
import sys
from pathlib import Path
from typing import TYPE_CHECKING


# Allow running this module directly from the tools/ directory
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from okcolor import hex_to_srgb, srgb_to_oklab
from semantic_tokens import (
    DEFAULT_SEMANTIC_TOKENS,
    get_variant_roles,
    load_semantic_tokens,
)

from validators.base import (
    CheckResult,
    GateResult,
    Severity,
    Status,
    ValidatorGate,
)


if TYPE_CHECKING:
    from collections.abc import Sequence


# ---------------------------------------------------------------------------
# Oklab distance utility
# ---------------------------------------------------------------------------


def oklab_distance(hex1: str, hex2: str) -> float:
    r1, g1, b1 = hex_to_srgb(hex1)
    L1, a1, b1_ = srgb_to_oklab(r1, g1, b1)
    r2, g2, b2 = hex_to_srgb(hex2)
    L2, a2, b2_ = srgb_to_oklab(r2, g2, b2)
    return math.sqrt((L1 - L2) ** 2 + (a1 - a2) ** 2 + (b1_ - b2_) ** 2)


# ---------------------------------------------------------------------------
# CVD gate
# ---------------------------------------------------------------------------

# Minimum Oklab distance threshold for adequate CVD separation.
# Below this threshold, two semantic colors are likely confused under CVD.
CVD_DISTANCE_THRESHOLD = 0.15
CVD_DISTANCE_WARN = 0.20
FOCUS_DISABLED_THRESHOLD = 0.10
FOCUS_DISABLED_WARN = 0.14

# specs/VALIDATORS_FRAMEWORK.md (GATE-003): CIEDE2000 between Brettel 1997
# simulations of the two colors, at least 10 for protan and deutan and 8 for
# tritan. Each CVD token variant is judged under the deficiency it serves.
SIMULATED_DE2000_THRESHOLDS = {"protan": 10.0, "deutan": 10.0, "tritan": 8.0}
DALTONLENS_PATH = (
    Path(__file__).resolve().parents[2] / "algorithms" / "DaltonLens-Python"
)


@functools.cache
def _brettel_simulator():
    if str(DALTONLENS_PATH) not in sys.path:
        sys.path.insert(0, str(DALTONLENS_PATH))
    from daltonlens import simulate

    return simulate, simulate.Simulator_Brettel1997()


def brettel_simulate_hex(hex_color: str, deficiency: str) -> str:
    """Return the sRGB color a full dichromat sees, as Brettel 1997 models it."""
    import numpy as np

    simulate, simulator = _brettel_simulator()
    rgb = [round(channel * 255) for channel in hex_to_srgb(hex_color)]
    image = np.array([[rgb]], dtype=np.uint8)
    out = simulator.simulate_cvd(
        image, simulate.Deficiency[deficiency.upper()], severity=1.0
    )
    return "#" + "".join(f"{int(v):02X}" for v in out[0, 0])


def _srgb_to_cielab(hex_color: str) -> tuple[float, float, float]:
    return srgb_float_to_cielab(hex_to_srgb(hex_color))


def srgb_float_to_cielab(srgb: Sequence[float]) -> tuple[float, float, float]:
    """CIELAB (D65) of an sRGB color given as floats in [0, 1]."""
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    # sRGB to CIE XYZ (D65), normalized by the D65 white of the same matrix.
    rows = (
        (0.4124564, 0.3575761, 0.1804375),
        (0.2126729, 0.7151522, 0.0721750),
        (0.0193339, 0.1191920, 0.9503041),
    )
    xyz = [sum(m * v for m, v in zip(row, linear, strict=True)) for row in rows]
    white = [sum(row) for row in rows]

    def f(t: float) -> float:
        return t ** (1 / 3) if t > (6 / 29) ** 3 else t / (3 * (6 / 29) ** 2) + 4 / 29

    fx, fy, fz = (f(v / w) for v, w in zip(xyz, white, strict=True))
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def ciede2000(
    lab1: tuple[float, float, float], lab2: tuple[float, float, float]
) -> float:
    """CIEDE2000 color difference (Sharma, Wu and Dalal 2005), kL = kC = kH = 1."""
    l1, a1, b1 = lab1
    l2, a2, b2 = lab2
    c_bar = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2
    g = 0.5 * (1 - math.sqrt(c_bar**7 / (c_bar**7 + 25**7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if c1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if c2p else 0.0
    dlp, dcp = l2 - l1, c2p - c1p
    if c1p * c2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    dhp_big = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dhp / 2))
    lbp, cbp = (l1 + l2) / 2, (c1p + c2p) / 2
    if c1p * c2p == 0:
        hbp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbp = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hbp = (h1p + h2p + 360) / 2
    else:
        hbp = (h1p + h2p - 360) / 2
    t = (
        1
        - 0.17 * math.cos(math.radians(hbp - 30))
        + 0.24 * math.cos(math.radians(2 * hbp))
        + 0.32 * math.cos(math.radians(3 * hbp + 6))
        - 0.20 * math.cos(math.radians(4 * hbp - 63))
    )
    d_theta = 30 * math.exp(-(((hbp - 275) / 25) ** 2))
    rc = 2 * math.sqrt(cbp**7 / (cbp**7 + 25**7))
    sl = 1 + 0.015 * (lbp - 50) ** 2 / math.sqrt(20 + (lbp - 50) ** 2)
    sc = 1 + 0.045 * cbp
    sh = 1 + 0.015 * cbp * t
    rt = -math.sin(math.radians(2 * d_theta)) * rc
    return math.sqrt(
        (dlp / sl) ** 2
        + (dcp / sc) ** 2
        + (dhp_big / sh) ** 2
        + rt * (dcp / sc) * (dhp_big / sh)
    )


def simulated_de2000(hex1: str, hex2: str, deficiency: str) -> float:
    return ciede2000(
        _srgb_to_cielab(brettel_simulate_hex(hex1, deficiency)),
        _srgb_to_cielab(brettel_simulate_hex(hex2, deficiency)),
    )


def derive_semantic_roles(
    variant_name: str,
    variant_tokens: dict[str, object],
    default_tokens: dict[str, object],
) -> dict[str, str | None]:
    del variant_name
    brand = variant_tokens.get("brand", {})
    default_brand = default_tokens.get("brand", {})
    gray = variant_tokens.get("gray", default_tokens.get("gray", {}))

    return {
        "danger": brand.get("accentStrong") or brand.get("accent"),
        "ally": brand.get("primaryStrong") or brand.get("primary"),
        "focus": brand.get("focusRing") or default_brand.get("focusRing"),
        "disabled": (
            brand.get("border")
            or gray.get("400")
            or gray.get("500")
            or default_brand.get("border")
        ),
        "interactable": brand.get("link")
        or brand.get("primaryStrong")
        or brand.get("primary"),
        "warning": brand.get("accent") or brand.get("accentStrong"),
        "info": brand.get("primary") or brand.get("primaryStrong") or brand.get("link"),
        "progress": brand.get("primaryStrong") or brand.get("primary"),
    }


def _role_color(role: object) -> str | None:
    if isinstance(role, dict):
        return role.get("color")
    if isinstance(role, str):
        return role
    return None


def semantic_redundancy_available_pair(
    role_a_name: str,
    role_b_name: str,
    variant_tokens: dict[str, object],
    semantic_roles: dict[str, object] | None = None,
) -> tuple[bool, str]:
    if semantic_roles is not None:
        role_a = semantic_roles.get(role_a_name, {})
        role_b = semantic_roles.get(role_b_name, {})
        redundancy_a = role_a.get("redundancy", {}) if isinstance(role_a, dict) else {}
        redundancy_b = role_b.get("redundancy", {}) if isinstance(role_b, dict) else {}

        if (
            redundancy_a.get("marker")
            and redundancy_b.get("marker")
            and redundancy_a.get("dash") is not None
            and redundancy_b.get("dash") is not None
        ):
            if redundancy_a.get("marker") == redundancy_b.get(
                "marker"
            ) and redundancy_a.get("dash") == redundancy_b.get("dash"):
                return (
                    False,
                    f"{role_a_name.title()} and {role_b_name} collapse to the same marker and dash",
                )
            return (
                True,
                f"Distinct semantic marker/dash backups exist for {role_a_name} and {role_b_name}",
            )

        icon_a = redundancy_a.get("icon")
        icon_b = redundancy_b.get("icon")
        pattern_a = redundancy_a.get("pattern")
        pattern_b = redundancy_b.get("pattern")
        label_a = redundancy_a.get("label")
        label_b = redundancy_b.get("label")
        if (
            (icon_a and icon_b and icon_a != icon_b)
            or (pattern_a and pattern_b and pattern_a != pattern_b)
            or (label_a and label_b and label_a != label_b)
        ):
            return (
                True,
                f"Distinct semantic icon/pattern backups exist for {role_a_name} and {role_b_name}",
            )
        return (
            False,
            f"{role_a_name.title()} and {role_b_name} lack distinct non-color redundancy",
        )

    viz = variant_tokens.get("viz", {})
    markers = viz.get("markers", [])
    dashes = viz.get("dashes", [])
    if len(markers) < 2 or len(dashes) < 2:
        return (
            False,
            f"Missing viz markers/dashes for {role_a_name}/{role_b_name} redundancy",
        )
    if markers[0] == markers[1] and dashes[0] == dashes[1]:
        return False, f"Fallback viz series collapse for {role_a_name}/{role_b_name}"
    return (
        True,
        f"Distinct fallback marker/dash backups exist for {role_a_name} and {role_b_name}",
    )


class CVDGate(ValidatorGate):
    """GATE-003: CVD - color vision deficiency separation check.

    Holds each variant's semantic pairs (primary and accent, danger and
    ally, focus and disabled) to an unsimulated Oklab distance, and each CVD
    variant's pairs to CIEDE2000 between Brettel 1997 simulations under its
    own deficiency, beside non-color redundancy checks.

    Usage
    -----
    gate = CVDGate(tokens_json_path)
    result = gate.validate()
    print(result)
    """

    gate_id = "GATE-003"
    gate_name = "CVD"
    severity = Severity.WARNING

    def __init__(
        self,
        tokens_json_path: Path | None = None,
        semantic_tokens_path: Path | None = None,
    ):
        if tokens_json_path is None:
            tokens_json_path = (
                Path(__file__).resolve().parents[2] / "tokens" / "color-tokens.json"
            )
        self.tokens_path = tokens_json_path
        self.semantic_tokens_path = semantic_tokens_path or DEFAULT_SEMANTIC_TOKENS

    def _append_distance_check(
        self,
        result: GateResult,
        *,
        name: str,
        color_a: str | None,
        color_b: str | None,
        fail_threshold: float,
        warn_threshold: float,
        simulate_as: str | None = None,
    ) -> None:
        if not color_a or not color_b:
            result.checks.append(
                CheckResult(
                    name=name,
                    status=Status.WARN,
                    message="Missing semantic color token(s)",
                )
            )
            return

        try:
            dist = oklab_distance(color_a, color_b)
        except (ValueError, Exception) as exc:
            result.checks.append(
                CheckResult(
                    name=name,
                    status=Status.FAIL,
                    message=f"Error computing distance: {exc}",
                )
            )
            return

        if dist >= warn_threshold:
            status = Status.PASS
            msg = f"Oklab distance {dist:.3f} >= {warn_threshold:.2f} (adequate)"
        elif dist >= fail_threshold:
            status = Status.WARN
            msg = (
                f"Oklab distance {dist:.3f} in borderline range "
                f"[{fail_threshold:.2f}, {warn_threshold:.2f})"
                " -- see docs/KNOWN_ISSUES.md KI-007"
            )
        else:
            status = Status.FAIL
            msg = (
                f"Oklab distance {dist:.3f} < {fail_threshold:.2f} "
                "(insufficient separation)"
                " -- see docs/KNOWN_ISSUES.md KI-007"
            )

        result.checks.append(
            CheckResult(
                name=name,
                status=status,
                message=msg,
                value=dist,
                threshold=fail_threshold,
            )
        )
        if simulate_as is not None:
            self._append_simulated_check(result, name, color_a, color_b, simulate_as)

    def _append_simulated_check(
        self,
        result: GateResult,
        name: str,
        color_a: str,
        color_b: str,
        deficiency: str,
    ) -> None:
        threshold = SIMULATED_DE2000_THRESHOLDS[deficiency]
        check_name = f"{name}/brettel-{deficiency}"
        try:
            de = simulated_de2000(color_a, color_b, deficiency)
        except (ImportError, ValueError) as exc:
            result.checks.append(
                CheckResult(
                    name=check_name,
                    status=Status.FAIL,
                    message=f"Error simulating {deficiency} vision: {exc}",
                )
            )
            return
        passed = de >= threshold
        result.checks.append(
            CheckResult(
                name=check_name,
                status=Status.PASS if passed else Status.FAIL,
                message=(
                    f"CIEDE2000 {de:.1f} between Brettel 1997 {deficiency} "
                    f"simulations {'>=' if passed else '<'} {threshold:.0f}"
                ),
                value=de,
                threshold=threshold,
            )
        )

    def validate(self, **kwargs) -> GateResult:
        result = self._make_result()
        tokens = json.loads(self.tokens_path.read_text())
        default_tokens = tokens["default"]
        semantic_payload = None
        if self.semantic_tokens_path.exists():
            semantic_payload = load_semantic_tokens(self.semantic_tokens_path)

        for variant_name, data in tokens.items():
            simulate_as = (
                variant_name if variant_name in SIMULATED_DE2000_THRESHOLDS else None
            )
            brand = data.get("brand", {})
            primary = brand.get("primaryStrong") or brand.get("primary")
            accent = brand.get("accentStrong") or brand.get("accent")
            self._append_distance_check(
                result,
                name=f"{variant_name}/primary-vs-accent",
                color_a=primary,
                color_b=accent,
                fail_threshold=CVD_DISTANCE_THRESHOLD,
                warn_threshold=CVD_DISTANCE_WARN,
                simulate_as=simulate_as,
            )

            semantic_roles = (
                get_variant_roles(semantic_payload, variant_name)
                if semantic_payload is not None
                and variant_name in semantic_payload.get("variants", {})
                else derive_semantic_roles(variant_name, data, default_tokens)
            )
            self._append_distance_check(
                result,
                name=f"{variant_name}/danger-vs-ally",
                color_a=_role_color(semantic_roles["danger"]),
                color_b=_role_color(semantic_roles["ally"]),
                fail_threshold=CVD_DISTANCE_THRESHOLD,
                warn_threshold=CVD_DISTANCE_WARN,
                simulate_as=simulate_as,
            )
            self._append_distance_check(
                result,
                name=f"{variant_name}/focus-vs-disabled",
                color_a=_role_color(semantic_roles["focus"]),
                color_b=_role_color(semantic_roles["disabled"]),
                fail_threshold=FOCUS_DISABLED_THRESHOLD,
                warn_threshold=FOCUS_DISABLED_WARN,
                simulate_as=simulate_as,
            )
            self._append_distance_check(
                result,
                name=f"{variant_name}/interactable-vs-disabled",
                color_a=_role_color(semantic_roles["interactable"]),
                color_b=_role_color(semantic_roles["disabled"]),
                fail_threshold=CVD_DISTANCE_THRESHOLD,
                warn_threshold=CVD_DISTANCE_WARN,
                simulate_as=simulate_as,
            )
            self._append_distance_check(
                result,
                name=f"{variant_name}/warning-vs-info",
                color_a=_role_color(semantic_roles.get("warning")),
                color_b=_role_color(semantic_roles.get("info")),
                fail_threshold=CVD_DISTANCE_THRESHOLD,
                warn_threshold=CVD_DISTANCE_WARN,
                simulate_as=simulate_as,
            )
            self._append_distance_check(
                result,
                name=f"{variant_name}/progress-vs-disabled",
                color_a=_role_color(semantic_roles.get("progress")),
                color_b=_role_color(semantic_roles["disabled"]),
                fail_threshold=CVD_DISTANCE_THRESHOLD,
                warn_threshold=CVD_DISTANCE_WARN,
                simulate_as=simulate_as,
            )

            redundancy_ok, redundancy_message = semantic_redundancy_available_pair(
                "danger",
                "ally",
                data,
                semantic_roles if semantic_payload is not None else None,
            )
            result.checks.append(
                CheckResult(
                    name=f"{variant_name}/danger-ally_redundancy",
                    status=Status.PASS if redundancy_ok else Status.FAIL,
                    message=redundancy_message,
                )
            )
            warning_redundancy_ok, warning_redundancy_message = (
                semantic_redundancy_available_pair(
                    "warning",
                    "info",
                    data,
                    semantic_roles if semantic_payload is not None else None,
                )
            )
            result.checks.append(
                CheckResult(
                    name=f"{variant_name}/warning-info_redundancy",
                    status=Status.PASS if warning_redundancy_ok else Status.FAIL,
                    message=warning_redundancy_message,
                )
            )
            progress_redundancy_ok, progress_redundancy_message = (
                semantic_redundancy_available_pair(
                    "progress",
                    "disabled",
                    data,
                    semantic_roles if semantic_payload is not None else None,
                )
            )
            result.checks.append(
                CheckResult(
                    name=f"{variant_name}/progress-disabled_redundancy",
                    status=Status.PASS if progress_redundancy_ok else Status.FAIL,
                    message=progress_redundancy_message,
                )
            )

        return result


if __name__ == "__main__":
    gate = CVDGate()
    result = gate.validate()
    print(result)
    raise SystemExit(0 if result.status != Status.FAIL else 1)
