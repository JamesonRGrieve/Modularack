# SPDX-License-Identifier: AGPL-3.0-or-later
"""Printed rails and shelves for commercial servers in four-post square-hole racks."""

import pytest
from build123d import Location, Part, Vector

from modularack.checks import check
from modularack.printability import overhangs
from modularack.servers import (
    DELL_R720,
    RACK_PITCH,
    WEDGE_SLOPE,
    Sacrifice,
    ServerRails,
    ServerSpec,
    rail_capacity,
    rail_strength,
    shelf_capacity,
)


@pytest.mark.parametrize("sacrifice", list(Sacrifice))
def test_r720_rails_print_and_assemble(sacrifice: Sacrifice) -> None:
    rails = ServerRails(sacrifice=sacrifice)
    report = check(rails)
    assert report.clean, report
    for name, part in rails.printable_parts().items():
        assert part.is_valid and len(part.solids()) == 1, name
        assert not overhangs(part), name


@pytest.mark.parametrize("sacrifice", list(Sacrifice))
def test_the_rails_carry_an_r720_with_margin(sacrifice: Sacrifice) -> None:
    margins = rail_strength(ServerRails(sacrifice=sacrifice).layout)
    assert min(margins.bending, margins.teeth, margins.knobs) >= 2.0
    assert margins.deflection < 1.0
    assert rail_capacity(ServerRails(sacrifice=sacrifice).layout) >= DELL_R720.mass


def test_the_rack_sets_every_span_in_steps_and_the_wedge_fills_the_rest() -> None:
    layout = ServerRails().layout
    slots = layout.slots("rear")
    zone = layout.wedge_zone[1] - layout.wedge_zone[0]
    for span in range(int(layout.span[0]), int(layout.span[1]) + 1):
        step = layout.setting(span)
        gap = span - (layout.span[0] + step * RACK_PITCH)
        # The rail fits, short by less than a step, which the wedge takes up by settling within its pocket.
        assert 0 <= gap < RACK_PITCH + 1e-9, span
        assert gap / WEDGE_SLOPE <= zone, span
        # Each step back, the rear segment's slots still take every rear tooth.
        for x in layout.teeth("rear"):
            assert any(abs(x - (s + step * RACK_PITCH)) < 1e-6 for s in slots), (span, x)


def test_no_rail_part_is_a_printed_pin_and_each_wedge_seats() -> None:
    rails = ServerRails()
    assert not any("_pin_" in name for name in rails.children), "no printed pins (#76)"
    g = rails.layout
    side = "left" if g.side > 0 else "right"
    wedge = rails.children[f"{rails.name}_{side}_wedge"].solids()["part"]
    rear = rails.children[f"{rails.name}_{side}_{len(g.segments()) - 1}"].solids()["part"]
    assert _overlap(wedge, rear) < 1e-3
    # Its taper stops it dropping, its key holds it across the rail, and the pocket floor stops it forward.
    for move in ((0.0, 0.0, -5.0), (0.0, g.side * 1.0, 0.0), (0.0, -g.side * 1.0, 0.0), (-1.0, 0.0, 0.0)):
        assert _overlap(_moved(wedge, *move), rear) > 0.1, move
    # It lifts out.
    assert _overlap(_moved(wedge, z=30.0), rear) < 1e-3


def test_a_span_range_too_wide_for_one_splice_plate_is_refused() -> None:
    with pytest.raises(ValueError, match="adjusts over"):
        ServerRails(span=(600.0, 760.0))


def test_a_server_too_narrow_for_the_ledges_is_refused() -> None:
    with pytest.raises(ValueError, match="too narrow"):
        ServerRails(server=ServerSpec("narrow", 1, 400.0, 43.0, 500.0, 10.0))


def test_a_shelf_prints_assembles_and_is_rated() -> None:
    rails = ServerRails(shelf=True)
    report = check(rails)
    assert report.clean, report
    # Limited by the rails or the beams' jigsaw knobs, well above a heavy server.
    assert DELL_R720.mass < shelf_capacity(rails) <= rails.shelf.capacity()


def test_a_shelf_needs_the_sacrificed_unit() -> None:
    with pytest.raises(ValueError, match=r"Sacrifice\.UNIT"):
        ServerRails(sacrifice=Sacrifice.HOLE, shelf=True)


def _overlap(a: Part, b: Part) -> float:
    common = a & b
    return sum(solid.volume for solid in common.solids()) if common else 0.0


def _moved(part: Part, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> Part:
    return part.moved(Location(Vector(x, y, z)))


@pytest.mark.parametrize("sacrifice", list(Sacrifice))
def test_a_fixed_rail_joint_is_a_jigsaw_held_by_a_clip_with_no_pins(sacrifice: Sacrifice) -> None:
    rails = ServerRails(sacrifice=sacrifice)
    g = rails.layout
    side = "left" if g.side > 0 else "right"
    fixed = [j for j in range(len(g.butts())) if not g.is_vernier(j)]
    assert fixed, "the default rail has a fixed joint"
    for j in fixed:
        assert f"{rails.name}_{side}_splice_{j}" not in rails.children
        assert not any(name.startswith(f"{rails.name}_{side}_pin_{j}") for name in rails.children)
        front, rear = (rails.children[f"{rails.name}_{side}_{k}"].solids()["part"] for k in (j, j + 1))
        clip = rails.children[f"{rails.name}_{side}_clip_{j}"].solids()["part"]
        assert _overlap(front, rear) < 1e-3
        # The knobs lock the butt against pulling apart along the rail, and against moving outboard.
        assert _overlap(_moved(rear, x=1.0), front) > 1.0
        assert _overlap(_moved(rear, y=g.side * 1.0), front) > 1.0
        # The rear segment lifts out inboard (it went in that way, after its front neighbour).
        for out in (1.0, 5.0, 13.0):
            assert _overlap(_moved(rear, y=-g.side * out), front) < 1e-3, out
        # The clip holds the webs together sideways, and lifts straight off.
        for piece in (front, rear):
            assert _overlap(clip, piece) < 1e-3
            assert _overlap(_moved(piece, y=-g.side * 1.0), clip) > 0.1
            for up in (1.0, 5.0, 16.0):
                assert _overlap(_moved(clip, z=up), piece) < 1e-3, up


def test_a_shelf_beam_is_two_halves_on_a_jigsaw_with_a_flush_clip() -> None:
    rails = ServerRails(shelf=True)
    assert not any("splice" in name and "_beam_" in name for name in rails.children)
    left = rails.children[f"{rails.name}_beam_0_left"].solids()["part"]
    right = rails.children[f"{rails.name}_beam_0_right"].solids()["part"]
    clip = rails.children[f"{rails.name}_beam_0_clip"].solids()["part"]
    _, top = rails.shelf.beam_z
    assert _overlap(left, right) < 1e-3
    assert _overlap(_moved(right, y=-1.0), left) > 1.0
    assert abs(clip.bounding_box().max.Z - top) < 1e-6, "flush under the deck"
    for half in (left, right):
        assert _overlap(clip, half) < 1e-3
        for up in (1.0, 5.0, 18.0):
            assert _overlap(_moved(clip, z=up), half) < 1e-3, up
