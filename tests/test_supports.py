# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rear supports (four-post racks) and side-web clamps (two-post channel racks)."""

import pytest

from modularack.chassis import EarStyle, RackChassis
from modularack.checks import check
from modularack.fea import GRAVITY, SAFETY_FACTOR, chassis_mass
from modularack.matrix import configurations
from modularack.printability import overhangs
from modularack.rear import OVERLAP, PIN_PITCH_FRONT, PIN_PITCH_REAR, RearLayout
from modularack.standards import RACK_19_INCH
from modularack.web import PostChannel, WebClamp, clamp_reaction


def _rear_chassis(span: tuple[float, float]) -> RackChassis:
    chassis = RackChassis(RACK_19_INCH, 1, 470, ear_style=EarStyle.SNAP, rear_support=span)
    chassis.build()
    return chassis


def test_a_rear_supported_chassis_prints_and_assembles() -> None:
    chassis = _rear_chassis((520, 640))
    report = check(chassis)
    assert report.clean, report
    for name in ("rear_arm_front", "rear_arm_rear", "rear_pin"):
        for side in ("left", "right"):
            part = chassis.printable_parts()[f"{chassis.name}_{side}_{name}"]
            assert part.is_valid and len(part.solids()) == 1
            assert not overhangs(part)


def test_the_vernier_locks_the_arms_at_every_millimetre_of_the_range() -> None:
    chassis = _rear_chassis((520, 640))
    arm = chassis.children[f"{chassis.name}_left_rear_arm_front"]
    layout = arm.layout  # type: ignore[attr-defined]
    assert isinstance(layout, RearLayout)
    front = layout.front_holes()
    for extra in range(0, int(layout.span) + 1):
        # Moving the rear arm back by `extra` moves its holes with it; some pair must line up within 0.5 mm.
        rear = [x + extra for x in layout.rear_holes()]
        assert min(abs(f - r) for f in front for r in rear) <= 0.5, extra
    assert pytest.approx(1.0) == PIN_PITCH_FRONT - PIN_PITCH_REAR
    assert OVERLAP >= PIN_PITCH_FRONT * PIN_PITCH_REAR


def test_a_rack_depth_range_too_long_for_the_bed_is_refused() -> None:
    with pytest.raises(ValueError, match="don't fit the bed"):
        _rear_chassis((520, 800))


def test_a_web_clamped_chassis_prints_and_assembles() -> None:
    chassis = RackChassis(RACK_19_INCH, 1, 470, ear_style=EarStyle.SNAP, one_piece=True, web_clamp=PostChannel())
    chassis.build()
    report = check(chassis)
    assert report.clean, report
    clamp = chassis.printable_parts()[f"{chassis.name}_left_web_clamp"]
    assert clamp.is_valid and len(clamp.solids()) == 1
    assert not overhangs(clamp)


def test_no_wall_seam_lands_on_a_web_clamps_tongue() -> None:
    # zr-retry-10in (2026-12-10): a 10 in snap-ear corner put a right-wall seam at x 87.5, and the next
    # segment's knob filled the front half of the tongue's pocket.
    (config,) = [c for c in configurations() if c.name == "10in_2U_none_snap_1p_support-web_tl-none_psu-none"]
    report = check(config.chassis())
    assert report.clean, report


def test_no_wall_seam_lands_on_a_rear_supports_tongue() -> None:
    # zr-matrix-9-15in (2026-12-14): a left-wall seam's knob filled 141.7 mm3 of the front arm's pocket.
    (config,) = [c for c in configurations() if c.name == "15in_1U_none_screw_support-rear_tl-none_psu-none"]
    report = check(config.chassis())
    assert report.clean, report


def test_a_chassis_deeper_than_the_shortest_rack_gets_no_rear_support() -> None:
    # zr-matrix-9-15in (2026-12-14): 578 mm deep, its rear tongue lay past the front arm's end (invalid arm).
    (config,) = [c for c in configurations() if c.name == "15in_3U_e-atx_hook_1p_support-rear_tl-box_psu-front"]
    with pytest.raises(ValueError, match="past the rear support's shortest rack depth"):
        config.chassis().build()


@pytest.mark.parametrize("units", [1, 4])
def test_the_web_clamps_grip_holds_twice_what_it_carries(units: int) -> None:
    chassis = RackChassis(RACK_19_INCH, units, 470, web_clamp=PostChannel())
    chassis.build()
    clamp = chassis.children[f"{chassis.name}_left_web_clamp"]
    assert isinstance(clamp, WebClamp)
    load = chassis_mass(chassis) * GRAVITY / 2
    assert clamp.capacity() >= SAFETY_FACTOR * clamp_reaction(load, chassis.depth, clamp)
