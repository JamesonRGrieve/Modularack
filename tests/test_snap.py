# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cantilever snaps hold a module's face plate to its side plates without screws."""

import pytest
from build123d import Location, Part, Vector

from modularack import snap
from modularack.plate import Frame, Plate
from modularack.printability import overhangs


def _pair(height: float = 40.0, face_thickness: float = 6.0) -> tuple[Plate, Plate]:
    """A side plate running back along x from the face plate's back, the face across y at x = 0."""
    t = face_thickness
    side = Plate("side", 120.0, height, 9.0, Frame(Vector(t, 0, 0), Vector(1, 0, 0), Vector(0, -1, 0)))
    face = Plate("face", 60.0, height, t, Frame(Vector(0, -20, 0), Vector(0, 1, 0), Vector(1, 0, 0)))
    return side, face


def _placed(plate: Plate, shift: Vector | None = None) -> Part:
    return plate.body().moved(Location(shift or Vector(0, 0, 0)) * plate.placement)


def _overlap(a: Part, b: Part) -> float:
    common = a & b
    return sum(s.volume for s in common.solids()) if common else 0.0


def test_the_arm_bends_within_the_strain_limit() -> None:
    assert snap.arm_strain() < snap.PLA_STRAIN_LIMIT / 2


def test_a_snapped_pair_seats_clean_and_holds_against_a_pull() -> None:
    side, face = _pair()
    assert snap.snap(side, 0.0, face) == 1
    fixed = _placed(face)
    assert _overlap(_placed(side), fixed) < 1e-3
    # Pulled apart, the tooth's square back meets the notch's ceiling once the play is taken up.
    assert _overlap(_placed(side, Vector(snap.CLEARANCE + 0.3, 0, 0)), fixed) > 0.05


def test_both_halves_of_a_snap_print_without_support() -> None:
    side, face = _pair()
    snap.snap(side, 0.0, face)
    # Each plate prints flat, its bed face (w = 0) down: the face plate front down.
    assert not overhangs(side.body())
    assert not overhangs(face.body())


def test_the_pocket_leaves_the_face_plates_front_whole() -> None:
    side, face = _pair()
    snap.snap(side, 0.0, face)
    front = face.body().faces().sort_by(lambda f: f.center().Z)[0]
    assert front.area == pytest.approx(face.length * face.width)


def test_snaps_keep_clear_of_the_side_plates_edges_and_fit_two_where_tall_enough() -> None:
    side, face = _pair(height=80.0)
    assert snap.snap(side, 0.0, face, 2) == 2
    for arm in (f for f in side.features if isinstance(f, snap.SnapArm)):
        assert arm.v0 - snap.FREE_SLOT >= snap.EDGE_KEEP
        assert arm.v0 + snap.ARM_ROOT + snap.RELIEF <= side.width - snap.EDGE_KEEP


def test_a_face_too_thin_for_a_blind_pocket_is_refused() -> None:
    side, face = _pair(face_thickness=4.0)
    with pytest.raises(ValueError, match="too thin"):
        snap.snap(side, 0.0, face)


def test_a_snap_reaching_the_far_end_mirrors() -> None:
    side = Plate("side", 120.0, 40.0, 9.0, Frame(Vector(126, 0, 0), Vector(-1, 0, 0), Vector(0, 1, 0)))
    mate = Plate("mate", 60.0, 40.0, 6.0, Frame(Vector(132, 20, 0), Vector(0, -1, 0), Vector(-1, 0, 0)))
    snap.snap(side, 0.0, mate)
    assert _overlap(_placed(side), _placed(mate)) < 1e-3


def test_a_plate_too_short_for_a_snap_is_refused() -> None:
    side, face = _pair(height=28.0)
    assert not snap.fits(side, 0.0, face)
    with pytest.raises(ValueError, match="too short"):
        snap.snap(side, 0.0, face)
