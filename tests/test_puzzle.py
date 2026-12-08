# SPDX-License-Identifier: AGPL-3.0-or-later
"""The screwless puzzle seam: it fits the bed, prints without supports, seats clean, drops in from above,
rests on its ledges and holds across the seam."""

import pytest
from build123d import Axis, Location, Part, Vector

from modularack import puzzle
from modularack.chassis import SEAM_STAGGER
from modularack.checks import check
from modularack.layout import PUZZLE_SPLICE, Bed, Panel, SeamStyle, follow_seams, plan_seams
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


def test_a_puzzled_one_piece_corner_puzzles_its_walls_with_teardrop_knobs_and_prints_without_support() -> None:
    chassis = chassis_19_inch(2, one_piece=True, puzzle_seams=True)
    assert not chassis.screwed_wall_seams
    left, right = chassis.left_wall, chassis.right_wall
    assert left.splice.style is right.splice.style is SeamStyle.PUZZLE
    # Each corner segment carries its seam's knobs, as teardrops: the left wall's at its low end, the right
    # wall's (whose corner is its last segment) flipped onto its high one.
    corner = left.segments[(0, 0)]
    assert all(f.down == 1 and not f.flip for f in corner.features if type(f) is puzzle.PuzzleKnob)
    assert not any(isinstance(f, puzzle.PuzzleRootRelief) for f in corner.features)
    corner = right.segments[(len(right.seams_u), 0)]
    assert any(type(f) is puzzle.PuzzleKnob and f.flip and f.down == 1 for f in corner.features)
    assert not any(isinstance(f, puzzle.PuzzleSocket) for f in corner.features)
    walls = {n: p for n, p in chassis.printable_parts().items() if "_left_wall" in n or "_right_wall" in n}
    assert walls
    assert [n for n, p in walls.items() if overhangs(p)] == []


@pytest.mark.parametrize("down", [1, -1])
def test_an_upright_knob_prints_standing_on_its_edge_where_a_round_one_cant(down: int) -> None:
    # Turn the knob's along axis so that `down` points to the bed.
    def standing(solid: Part) -> Part:
        return solid.rotate(Axis.X, -90 * down)

    assert overhangs(standing(puzzle.knob_solid(9.0)))
    assert not overhangs(standing(puzzle.knob_solid(9.0, down=down)))


def test_an_upright_knobs_socket_takes_it_with_clearance_all_round() -> None:
    knob = puzzle.knob_solid(9.0, down=1)
    socket = puzzle.knob_solid(9.0, puzzle.CLEARANCE, down=1)
    assert _overlap(knob, socket) == pytest.approx(knob.volume, rel=1e-6)
    above, below = puzzle.upright_extent(0.0)
    box = knob.bounding_box()
    assert abs(box.min.Y + above) < 1e-6
    assert below <= box.max.Y


@pytest.mark.parametrize("at_start", [True, False])
def test_upright_knobs_seat_clean_lift_out_and_hold_across_the_seam(at_start: bool) -> None:
    start, end = int(at_start), int(not at_start)
    panel = Panel("upright", 450, 81, 9, FRAME, Bed(), splice=PUZZLE_SPLICE, upright_start=start, upright_end=end)
    i = 0 if at_start else len(panel.seams_u) - 1
    low, high = panel.segments[(i, 0)], panel.segments[(i + 1, 0)]
    # A flipped seam's knobs stand on its high segment.
    knobs, sockets = (low, high) if at_start else (high, low)
    assert any(type(f) is puzzle.PuzzleKnob for f in knobs.features)
    assert all(f.down == 1 and f.flip is not at_start for f in knobs.features if type(f) is puzzle.PuzzleKnob)
    assert any(isinstance(f, puzzle.PuzzleSocket) for f in sockets.features)
    fixed = _placed(sockets)
    assert _overlap(_placed(knobs), fixed) < 1e-3
    assert _overlap(_placed(knobs, Vector(0, 0, 0.5)), fixed) < 1e-3
    assert _overlap(_placed(knobs, Vector(0, 0, -0.3)), fixed) > 0.1
    assert _overlap(_placed(knobs, Vector(-0.3 if at_start else 0.3, 0, 0)), fixed) > 0.1


def test_follow_seams_leaves_room_for_seams_only_at_the_given_ones() -> None:
    keepouts = follow_seams([120.0, 250.0], 371.0, 13.0)
    assert plan_seams(371.0, 229.0, keepouts, 13.0) == pytest.approx([120.0, 250.0], abs=0.5)


def test_a_puzzled_10_inch_1u_staggers_its_wall_seams_against_the_floors_and_the_covers() -> None:
    chassis = chassis_10_inch(1, puzzle_seams=True)
    for wall_seam in chassis.left_wall.seams_u:
        assert all(abs(wall_seam - s) >= SEAM_STAGGER for s in chassis.floor.seams_u + chassis.cover.seams_u)
    report = check(chassis)
    assert report.clean, report


def test_a_segment_planned_to_the_bed_edge_with_its_knobs_still_fits() -> None:
    bed = Bed()
    assert bed.fits((bed.usable_x + 1e-4, 81.0, 9.0))
    assert not bed.fits((bed.usable_x + 0.5, 81.0, 9.0))


def test_a_puzzle_seams_band_reaches_only_the_knobs_root_in_front_of_it() -> None:
    zone, before = PUZZLE_SPLICE.zone, PUZZLE_SPLICE.zone_before
    assert before < zone
    keepouts = [(200.0, 225.0)]
    assert len(plan_seams(461.0, 229.0, keepouts, zone, last_extra=PUZZLE_SPLICE.reach)) == 2
    seams = plan_seams(461.0, 229.0, keepouts, zone, last_extra=PUZZLE_SPLICE.reach, zone_before=before)
    assert len(seams) == 1
    assert seams[0] - before >= 225.0


def test_the_splice_zone_check_keeps_the_same_lopsided_band_as_the_planner() -> None:
    panel = Panel("lopsided", 461.0, 81.0, 9.0, FRAME, Bed(), [(200.0, 225.0)], splice=PUZZLE_SPLICE)
    (seam,) = panel.seams_u
    assert not panel.in_splice_zone(seam - PUZZLE_SPLICE.zone_before - 0.6, 40.0, 0.5)
    assert panel.in_splice_zone(seam + PUZZLE_SPLICE.zone - 0.1, 40.0, 0.0)
