# SPDX-License-Identifier: AGPL-3.0-or-later
"""The expansion mismatch: growth by the formula, play only on square-hole ears, nothing in a rack of the
chassis's own filament."""

import math

import pytest

from modularack.chassis import FLOOR_THICKNESS, EarStyle
from modularack.cte import EXPANSION, RACKS, buckling_strain, first_failure, mount_play, rows
from modularack.hooks import HOOK_SIDE_CLEARANCE
from modularack.reference import chassis_10_inch, chassis_19_inch
from modularack.thermal import REFERENCE_TEMPERATURE


def test_growth_follows_the_mismatch_and_the_span() -> None:
    chassis = chassis_19_inch(1)
    found = rows("c", chassis)
    row = next(r for r in found if r.rack == "steel" and r.material == "pla" and r.temperature == 50)
    expected = (EXPANSION["pla"][0] - RACKS["steel"][0]) * chassis.rack.hole_spacing * (50 - REFERENCE_TEMPERATURE)
    assert row.growth_mm == pytest.approx(expected)
    assert row.play_mm == 0.0
    assert row.constrained_strain == pytest.approx(expected / chassis.rack.hole_spacing)


def test_a_rack_of_the_same_filament_never_fails() -> None:
    found = rows("c", chassis_19_inch(1))
    for key in EXPANSION:
        assert all(r.growth_mm == 0 for r in found if r.rack == f"printed-{key}" and r.material == key)
        assert first_failure(found, f"printed-{key}", key) is None


def test_square_hole_ears_have_play_and_screwed_ears_none() -> None:
    assert mount_play(chassis_19_inch(1)) == 0.0
    assert mount_play(chassis_10_inch(1, EarStyle.HOOK)) == pytest.approx(2 * HOOK_SIDE_CLEARANCE)


def test_buckling_strain_is_a_simply_supported_plate() -> None:
    chassis = chassis_19_inch(1)
    a, b = chassis.floor_width, chassis.depth
    k = min((m * b / a + a / (m * b)) ** 2 for m in range(1, 6))
    assert k >= 4 - 1e-9
    expected = k * math.pi**2 / (12 * (1 - 0.36**2)) * (FLOOR_THICKNESS / b) ** 2
    assert buckling_strain(chassis, 0.36) == pytest.approx(expected)
