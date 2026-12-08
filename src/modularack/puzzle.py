# SPDX-License-Identifier: AGPL-3.0-or-later
"""A screwless panel seam: jigsaw knobs on one segment's edge, dropped into sockets in its neighbour's.

The knob is an in-plane profile, a neck from the seam line ending in a round head, so it prints standing
on the bed like any edge of the plate, and it carries tension and shear across the seam in the layers'
plane (PLA joinery tests put a rounded "C" head ahead of a dovetail: Galway/ATU, Results in Engineering,
2026, doi 10.1016/j.rineng.2026.113437). With the panel's butting edges bearing in compression, a row of
knobs also carries the panel's in-plane bending across the seam, like a bolted flange.

Out of plane, a jigsaw is a hinge. So the knob's lower part (toward the bed face) is narrower by
`SHOULDER` all round, stepping out at `FLARE_DEGREES` (an overhang that prints), and the socket has the matching
ledge, whose face looks up. The knob's segment drops in from above and rests on its neighbour's ledges: it
can't move down past them. A panel that sags under load tries to push the knobs down out of their sockets
(the knob, on the far side of the seam from its own segment, swings down with it), so the ledges stop a
seam from hinging that way.

All knobs of a seam belong to its low segment (the one at smaller u or v), so every segment drops onto the
ones above it: assemble from the highest-numbered segment down. A knob stands `REACH` out past its
segment's edge, so the low segment's length leaves that much of the bed free.

A segment that prints standing on one of its edges (a one-piece corner's wall segment, printed upright with
its ear) would leave the knob's undersides as ceilings: the round head's lower half, and the neck's lower
edge cantilevered out from the segment. Its knobs are teardrops instead (`down`): the head comes to a 45
degree point below, and the neck's lower edge rises at 45 degrees from a wider root to meet the head's back
flank. The socket's lower jaw becomes a square tooth in the notch between them, so the head still hooks on
both sides, on its round back above and on a 45 degree flank below, as a dovetail's would. Printed upright
the knob's outline is laid down by the layers, not traced by the nozzle, so it needs no mouse ears.
A seam whose high segment prints upright puts its knobs on that segment instead (`flip`): sockets can't
print standing up, their jaws would hang over the neck's slot. That segment then drops onto its low
neighbour's ledges, so the neighbour goes in first.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import Circle, Edge, Face, Part, Plane, Pos, Rectangle, Sketch, Solid, Vector, Wire, extrude

from .plate import Feature, Plate
from .relief import MOUSE_EAR

NECK = 6.0
"""Width of the neck where it leaves the segment's edge."""
HEAD_RADIUS = 4.5
HEAD_OFFSET = 6.5
"""From the seam line to the head's centre."""
REACH = HEAD_OFFSET + HEAD_RADIUS
SHOULDER = 1.0
"""How much narrower the knob's lower part is, all round."""
FLARE_DEGREES = 40.0
"""The step out from the lower part, from vertical: inside the 45 degree limit, with room for the drafted
round face (a tessellated cone read 45.7 degrees at exactly 45)."""
FLARE_HEIGHT = SHOULDER / math.tan(math.radians(FLARE_DEGREES))
SHOULDER_HEIGHT = 3.0
"""From the bed face to where the knob starts to widen."""
CLEARANCE = 0.15
"""Per side, knob to socket: a snug fit (CAD and 3D Design 4: 0.1-0.15 mm)."""
PITCH = 30.0
END_MARGIN = 18.0
"""From a seam's panel-edge ends to the nearest knob's centre line: clear of whatever stands on or joins the
panel along its edges (a wall on a floor's edge, its inserts or dovetail groove, 3 + 9 mm in)."""


APEX = HEAD_OFFSET + NECK / 2 - HEAD_RADIUS * math.sqrt(2)
"""An upright knob's notch apex, from the seam line: where the head's lower flank meets the neck's lower edge,
one neck width from the neck's upper edge."""
ROOT_LINE = APEX + NECK / 2
"""An upright knob's neck's lower edge is the line across + below = this (below: along, toward the bed)."""


def _profile(grow: float) -> Sketch:
    """The knob's outline in (across the seam, along it), grown outward by `grow` (negative shrinks)."""
    neck = Pos((HEAD_OFFSET - 1.0) / 2, 0) * Rectangle(HEAD_OFFSET + 1.0, NECK + 2 * grow)
    head = Pos(HEAD_OFFSET, 0) * Circle(HEAD_RADIUS + grow)
    return neck + head


def _upright_outline(grow: float, down: int) -> Wire:
    """An upright knob's outline in (across, along), grown outward by `grow`: a teardrop head pointing `down`
    (+1 or -1 along), the neck's lower edge rising at 45 degrees from its root (module docstring).

    Built edge by edge, so every grow gives the same edges in the same order and the flare lofts between two
    of them: OCCT's 2D offset of this outline fails at the notch's apex.
    """
    if down not in (1, -1):
        raise ValueError(f"down must be +1 or -1, not {down}")
    r, n, lean = HEAD_RADIUS + grow, NECK / 2 + grow, grow * math.sqrt(2)

    def at(a: float, below: float) -> Vector:
        return Vector(a, down * below, 0)

    root_top = at(-1.0, -n)
    junction = at(HEAD_OFFSET - math.sqrt(r * r - n * n), -n)
    front = at(HEAD_OFFSET + r, 0.0)
    shoulder = at(HEAD_OFFSET + r / math.sqrt(2), r / math.sqrt(2))
    tip = at(HEAD_OFFSET, r * math.sqrt(2))
    # The head's back flank runs on, tangent to the head, up to the notch's apex.
    apex = at(APEX, NECK / 2 + lean)
    root_bottom = at(-1.0, ROOT_LINE + lean + 1.0)
    return Wire(
        [
            Edge.make_line(root_top, junction),
            Edge.make_three_point_arc(junction, front, shoulder),
            Edge.make_line(shoulder, tip),
            Edge.make_line(tip, apex),
            Edge.make_line(apex, root_bottom),
            Edge.make_line(root_bottom, root_top),
        ]
    )


def upright_extent(grow: float) -> tuple[float, float]:
    """How far an upright knob (or its socket) reaches along the seam: above (away from the bed) and below."""
    r = HEAD_RADIUS + grow
    return r, max(ROOT_LINE + grow * math.sqrt(2), r * math.sqrt(2))


def _ears(points: list[tuple[float, float]], thickness: float) -> Part:
    """Vertical mouse-ear reliefs of radius `MOUSE_EAR` at these (across, along) centres, through the plate."""
    sketch = Circle(MOUSE_EAR)
    parts = [
        extrude(Plane.XY.offset(-1) * (Pos(a, b) * sketch), amount=thickness + 2, dir=(0, 0, 1)) for a, b in points
    ]
    first, *rest = parts
    return first.fuse(*rest).clean() if rest else first


def root_ear_centres() -> list[tuple[float, float]]:
    """Where the neck leaves the segment's edge: reliefs in the edge, each touching its corner."""
    d = MOUSE_EAR / math.sqrt(2)
    return [(-d, side * (NECK / 2 + d)) for side in (1, -1)]


ROOT_DEPTH = MOUSE_EAR * (1 + 1 / math.sqrt(2))
"""How far the root reliefs reach in front of the seam, into the knob's own segment."""


def head_ear_centres() -> list[tuple[float, float]]:
    """Where the neck meets the back of the head: reliefs in the head, each touching its corner."""
    junction = HEAD_OFFSET - math.sqrt(HEAD_RADIUS**2 - (NECK / 2) ** 2)
    d = MOUSE_EAR / math.sqrt(2)
    return [(junction + d, side * (NECK / 2 + d)) for side in (1, -1)]


def knob_solid(thickness: float, grow: float = 0.0, down: int = 0) -> Part:
    """The knob (grow 0) or its socket (grow `CLEARANCE`), in (across, along, w), seam line at across 0.

    Below the shoulder it is `SHOULDER` narrower all round; it widens at `FLARE_DEGREES` up to full size.
    `down`: an upright knob's teardrop outline (`_upright_outline`).
    """
    if not 0 < SHOULDER_HEIGHT < SHOULDER_HEIGHT + FLARE_HEIGHT < thickness:
        raise ValueError(f"A {thickness} mm panel is too thin for a puzzle seam's shoulder")
    narrow = grow - SHOULDER
    top = SHOULDER_HEIGHT + FLARE_HEIGHT
    if down:
        low, high = _upright_outline(narrow, down), _upright_outline(grow, down)
        lower = extrude(Face(low), amount=SHOULDER_HEIGHT, dir=(0, 0, 1))
        flare = Solid.make_loft([Pos(0, 0, SHOULDER_HEIGHT) * low, Pos(0, 0, top) * high], ruled=True)
        upper = extrude(Pos(0, 0, top) * Face(high), amount=thickness - top, dir=(0, 0, 1))
        return lower.fuse(flare, upper).clean()
    lower = extrude(Plane.XY * _profile(narrow), amount=SHOULDER_HEIGHT, dir=(0, 0, 1))
    flare = extrude(
        Plane.XY.offset(SHOULDER_HEIGHT) * _profile(narrow),
        amount=FLARE_HEIGHT,
        dir=(0, 0, 1),
        taper=-FLARE_DEGREES,
    )
    upper = extrude(
        Plane.XY.offset(top) * _profile(grow),
        amount=thickness - top,
        dir=(0, 0, 1),
    )
    solid = lower.fuse(flare, upper).clean()
    if grow <= 0:
        # The knob's own inside corners, where the socket's jaw tips sit.
        solid = solid.cut(_ears(head_ear_centres(), thickness)).clean()
    return solid


@dataclass
class PuzzleKnob(Feature):
    """A knob at one station of a seam, added to the seam's low segment.

    `seam` is the seam line in this plate's own u (`along_u`) or v; `station` is the position along the
    seam in the plate's other coordinate. Across the seam always runs toward higher u (or v): from the
    knob's segment into the socket's, or toward lower u (or v) when `flip`ped: a knob on a seam's high segment.

    `down` (+1 or -1, 0 for a segment printed flat): the direction along the seam, in the plate's v (or u),
    that points to the bed when the knob's segment prints upright; the knob is then a teardrop
    (module docstring). A socket takes its knob's `flip` and `down`.
    """

    seam: float
    along_u: bool
    station: float
    flip: bool = False
    down: int = 0
    additive = True
    grow = 0.0

    def shape(self, plate: Plate) -> Part:
        return self._placed(knob_solid(plate.thickness, self.grow, self._down()))

    def _frame(self) -> Plane:
        # (across, along, w) -> the plate's (u, v, w).
        sign = -1 if self.flip else 1
        if self.along_u:
            return Plane(origin=(self.seam, self.station, 0), x_dir=(sign, 0, 0), z_dir=(0, 0, 1))
        return Plane(origin=(self.station, self.seam, 0), x_dir=(0, sign, 0), z_dir=(0, 0, 1))

    def _along_sign(self) -> int:
        """+1 where the knob's along axis runs toward higher plate v (or u), -1 where it runs the other way."""
        along: Vector = self._frame().y_dir
        return round(along.Y if self.along_u else along.X)

    def _down(self) -> int:
        """`down` in the knob's own (across, along)."""
        return self.down * self._along_sign()

    def _placed(self, solid: Part) -> Part:
        return self._frame() * solid

    def extent(self, plate: Plate) -> tuple[tuple[float, float, float, float] | None, tuple[float, float]]:
        if self.down:
            above, below = upright_extent(self.grow)
            b0, b1 = sorted((self.station - self.down * above, self.station + self.down * below))
        else:
            half = max(HEAD_RADIUS, NECK / 2) + self.grow
            b0, b1 = self.station - half, self.station + half
        if self.flip:
            a0, a1 = self.seam - REACH - self.grow, self.seam + 1.0
        else:
            a0, a1 = self.seam - 1.0, self.seam + REACH + self.grow
        region = (a0, b0, a1, b1) if self.along_u else (b0, a0, b1, a1)
        return region, (0.0, plate.thickness)


@dataclass
class PuzzleRootRelief(PuzzleKnob):
    """Mouse ears in the knob segment's edge at the knob's root, where the socket's jaws' corners sit."""

    additive = False

    def shape(self, plate: Plate) -> Part:
        if self.down:
            raise ValueError("An upright knob needs no root reliefs (puzzle module docstring)")
        return self._placed(_ears(root_ear_centres(), plate.thickness))


@dataclass
class PuzzleSocket(PuzzleKnob):
    """The knob's socket, cut into the seam's high segment (its seam line is that plate's u or v = 0)."""

    additive = False
    grow = CLEARANCE

    def grown(self, plate: Plate, by: float) -> Part:
        # OCCT's offset gives a null shape on the socket's shoulder and flare: grow its outline instead, which
        # keeps the narrow lower part and the flare exactly.
        return self._placed(knob_solid(plate.thickness, self.grow + by, self._down()))


def stations(span: float, start: float, end: float) -> list[float]:
    """Knob stations along a seam `span` long, `start`/`end` kept clear at its ends, about `PITCH` apart."""
    run = span - start - end
    if run < 0:
        # A short seam (a 1U wall's height): one knob in the middle, if the knob and its ears fit at all.
        if span < 2 * (HEAD_RADIUS + CLEARANCE + MOUSE_EAR + 2.0):
            raise ValueError(f"A {span:.1f} mm seam is too short for a puzzle knob")
        return [span / 2]
    count = max(1, round(run / PITCH) + 1) if run >= PITCH / 2 else 1
    if count == 1:
        return [start + run / 2]
    return [start + run * k / (count - 1) for k in range(count)]
