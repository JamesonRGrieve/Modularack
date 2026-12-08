# SPDX-License-Identifier: AGPL-3.0-or-later
"""The printed rack frame: puzzle-seamed panels, and posts that stand in the base and carry the top on sliding
dovetails instead of screws."""

from build123d import Location, Part, Vector

from modularack import lid, toolless
from modularack.checks import check
from modularack.layout import Panel, SeamStyle
from modularack.plate import Plate
from modularack.rack import POST_LIP, PrintedRack
from modularack.reference import RACK_19_INCH_DEPTH, RACK_19_INCH_UNITS
from modularack.standards import RACK_10_INCH, RACK_19_INCH


def _rack(puzzle_seams: bool = True, dovetail_posts: bool = True) -> PrintedRack:
    return PrintedRack(
        RACK_19_INCH, RACK_19_INCH_UNITS, RACK_19_INCH_DEPTH, puzzle_seams=puzzle_seams, dovetail_posts=dovetail_posts
    )


def _plates(panel: Panel) -> list[Plate]:
    return list(panel.segments.values())


def _posts(rack: PrintedRack) -> list[Plate]:
    return [c for c in rack.descendants() if isinstance(c, Plate) and "_post" in c.name]


def _placed(plate: Plate, shift: Vector | None = None, parent: Location | None = None) -> Part:
    """`plate` in the rack's frame (its parent's placement first), optionally shifted."""
    return plate.body().moved(Location(shift or Vector(0, 0, 0)) * (parent or Location()) * plate.placement)


def _overlap(a: Part, b: Part) -> float:
    common = a & b
    return sum(s.volume for s in common.solids()) if common else 0.0


def test_a_printed_racks_panels_puzzle_their_seams_with_no_splice_screws() -> None:
    puzzled = _rack()
    sides = [c for c in puzzled.children.values() if isinstance(c, Panel) and c.name.endswith("_side")]
    panels = [puzzled.base, puzzled.top, *sides]
    assert any(p.seams_u or p.seams_v for p in panels)
    for panel in panels:
        assert panel.splice.style is SeamStyle.PUZZLE, panel.name
        assert not panel.splice_plates and not panel.screws, panel.name
    screwed = _rack(puzzle_seams=False, dovetail_posts=False)
    assert sum(puzzled.bill_of_materials().values()) < sum(screwed.bill_of_materials().values())


def test_every_post_end_stands_on_a_dovetail_with_its_groove_in_the_base_or_top() -> None:
    rack = _rack()
    posts = _posts(rack)
    tabs = [f for p in posts for f in p.features if isinstance(f, lid.CoverTab)]
    sockets = [f for panel in (rack.base, rack.top) for p in _plates(panel) for f in p.features]
    sockets = [f for f in sockets if isinstance(f, toolless.FloorSocket) and f.along_v]
    # Four corners, a foot and a head each.
    assert len(tabs) == len(sockets) == 8
    assert rack.base.length == rack.depth + 2 * POST_LIP


def test_a_post_locks_into_the_base_sliding_plus_y_and_cant_lift() -> None:
    rack = _rack()
    post = next(p for p in _posts(rack) if p.name.endswith("left_front_post0"))
    base = _plates(rack.base)
    fixed = [_placed(p, parent=rack.base.placement) for p in base]
    assert sum(_overlap(_placed(post), f) for f in fixed) < 1e-3
    # Locked, it can't lift; slid back -y to its window, it lifts out.
    assert sum(_overlap(_placed(post, Vector(0, 0, 0.5)), f) for f in fixed) > 0.1
    back = Vector(0, -lid.SLIDE - lid.CLEARANCE, 0)
    assert sum(_overlap(_placed(post, back), f) for f in fixed) < 1e-3
    assert sum(_overlap(_placed(post, back + Vector(0, 0, 3 * lid.TAB_TOP)), f) for f in fixed) < 1e-3


def test_a_dovetailed_two_post_rack_prints_without_support_and_checks_clean() -> None:
    report = check(PrintedRack(RACK_10_INCH, 4, 200, four_post=False))
    assert report.clean, report
