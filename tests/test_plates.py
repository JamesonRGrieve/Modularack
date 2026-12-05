# SPDX-License-Identifier: AGPL-3.0-or-later
"""Large-format beds and the print count: a bed from its size, seams where a wall bends least, fewer segments
on a bigger bed, and parts packed onto the fewest plates."""

import pytest
from build123d import Box, Pos, Vector

from modularack.layout import MK3S_BED, Bed, Panel, plan_seams
from modularack.plate import Frame
from modularack.plates import GAP, pack

FRAME = Frame(Vector(0, 0, 0), Vector(1, 0, 0), Vector(0, 0, 1))


def test_a_bed_parses_from_its_size() -> None:
    bed = Bed.parse("350 x 320x400")
    assert (bed.x, bed.y, bed.z) == (350, 320, 400)
    with pytest.raises(ValueError, match="XxYxZ"):
        Bed.parse("350x350")


def test_wall_seams_go_as_far_back_as_the_bed_allows() -> None:
    even = plan_seams(500, 240, [], 14)
    back = plan_seams(500, 240, [], 14, from_start=True)
    assert len(back) == len(even) == 2
    assert back[0] == pytest.approx(240) and back[0] > even[0]
    assert all(b - a <= 240 for a, b in zip([0.0, *back], [*back, 500.0], strict=True))


def test_a_large_bed_cuts_a_panel_into_fewer_segments() -> None:
    small = Panel("p", 480, 430, 7, FRAME, MK3S_BED)
    large = Panel("p", 480, 430, 7, FRAME, Bed(500, 500, 400))
    assert len(small.segments) > 1
    assert len(large.segments) == 1


def test_parts_pack_onto_the_fewest_plates() -> None:
    bed = Bed(250, 210, 210)
    tile = Pos(0, 0, 5) * Box(100, 90, 10)
    plates = pack({f"t{i}": tile for i in range(4)}, bed)
    # Two tiles fit side by side and two shelves deep on one plate.
    assert len(plates) == 1
    big = Pos(0, 0, 5) * Box(230, 190, 10)
    plates = pack({"a": big, "b": big, "c": tile}, bed)
    assert len(plates) == 3
    for plate in plates:
        for placed in plate.parts:
            assert placed.x + placed.size_x <= bed.usable_x + GAP
            assert placed.y + placed.size_y <= bed.usable_y


def test_a_part_too_big_for_the_bed_raises() -> None:
    with pytest.raises(ValueError, match="doesn't fit"):
        pack({"slab": Box(300, 100, 5)}, MK3S_BED)
