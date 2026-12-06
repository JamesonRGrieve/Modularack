# SPDX-License-Identifier: AGPL-3.0-or-later
"""The screwless puzzle seam: it fits the bed, prints without supports, seats clean, drops in from above,
rests on its ledges and holds across the seam."""

import pytest
from build123d import Location, Part, Vector

from modularack import puzzle
from modularack.checks import check
from modularack.layout import PUZZLE_SPLICE, Bed, Panel, SeamStyle
from modularack.plate import Frame, Plate
from modularack.printability import fits_bed, overhangs
from modularack.reference import chassis_10_inch, chassis_19_inch

FRAME = Frame(Vector(0, 0, 0), Vector(1, 0, 0), Vector(0, 0, 1))


def _panel() -> Panel:
    return Panel("p", 450, 448, 7, FRAME, Bed(), splice=PUZZLE_SPLICE)


def _placed(plate: Plate, shift: Vector | None = None) -> Part:
    return plate.body().moved(Location(shift or Vector(0, 0, 0)) * plate.placement)


def _overlap(a: Part, b: Part) -> float:
    common = a & b
    return sum(s.volume for s in common.solids()) if common else 0.0


def test_segments_with_their_knobs_fit_the_bed_and_need_no_screws() -> None:
    panel = _panel()
    assert len(panel.segments) == 6
    assert not panel.splice_plates and not panel.screws
    for plate in panel.segments.values():
        assert fits_bed(plate.body(), Bed()), plate.name


def test_segments_print_without_supports() -> None:
    for plate in _panel().segments.values():
        assert not overhangs(plate.body()), plate.name


def test_knobs_seat_clean_lift_out_and_rest_on_their_ledges() -> None:
    panel = _panel()
    low, high = panel.segments[(0, 0)], panel.segments[(1, 0)]
    assert any(type(f) is puzzle.PuzzleKnob for f in low.features)
    assert any(isinstance(f, puzzle.PuzzleSocket) for f in high.features)
    fixed = _placed(high)
    assert _overlap(_placed(low), fixed) < 1e-3
    # Lifting out is free; pushing down past the ledge, or pulling apart across the seam, is not.
    assert _overlap(_placed(low, Vector(0, 0, 0.5)), fixed) < 1e-3
    assert _overlap(_placed(low, Vector(0, 0, -0.3)), fixed) > 0.1
    assert _overlap(_placed(low, Vector(-0.3, 0, 0)), fixed) > 0.1


def test_a_panel_too_thin_for_the_shoulder_raises() -> None:
    with pytest.raises(ValueError, match="too thin"):
        puzzle.knob_solid(puzzle.SHOULDER_HEIGHT + puzzle.FLARE_HEIGHT)


def test_a_chassis_with_puzzle_seams_has_no_splice_screws_and_checks_clean() -> None:
    chassis = chassis_10_inch(1, toolless_box=True, puzzle_seams=True)
    for name in ("floor", "cover", "left_wall", "right_wall", "rear_wall"):
        panel = getattr(chassis, name)
        assert not panel.splice_plates and not panel.screws, name
    report = check(chassis)
    assert report.clean, report


def test_a_puzzled_19_inch_1u_keeps_screwed_side_wall_seams_and_puzzles_the_rest() -> None:
    chassis = chassis_19_inch(1, puzzle_seams=True)
    assert chassis.screwed_wall_seams
    for name in ("left_wall", "right_wall"):
        assert getattr(chassis, name).splice.style is SeamStyle.STRIP, name
    for name in ("floor", "cover", "rear_wall"):
        assert getattr(chassis, name).splice.style is SeamStyle.PUZZLE, name


def test_a_puzzled_19_inch_2u_puzzles_its_side_walls_too() -> None:
    chassis = chassis_19_inch(2, puzzle_seams=True)
    assert not chassis.screwed_wall_seams
    assert chassis.left_wall.splice.style is SeamStyle.PUZZLE
