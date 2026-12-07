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
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from build123d import Circle, Part, Plane, Pos, Rectangle, Sketch, extrude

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


def _profile(grow: float) -> Sketch:
    """The knob's outline in (across the seam, along it), grown outward by `grow` (negative shrinks)."""
    neck = Pos((HEAD_OFFSET - 1.0) / 2, 0) * Rectangle(HEAD_OFFSET + 1.0, NECK + 2 * grow)
    head = Pos(HEAD_OFFSET, 0) * Circle(HEAD_RADIUS + grow)
    return neck + head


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


def knob_solid(thickness: float, grow: float = 0.0) -> Part:
    """The knob (grow 0) or its socket (grow `CLEARANCE`), in (across, along, w), seam line at across 0.

    Below the shoulder it is `SHOULDER` narrower all round; it widens at `FLARE_DEGREES` up to full size.
    """
    if not 0 < SHOULDER_HEIGHT < SHOULDER_HEIGHT + FLARE_HEIGHT < thickness:
        raise ValueError(f"A {thickness} mm panel is too thin for a puzzle seam's shoulder")
    narrow = grow - SHOULDER
    lower = extrude(Plane.XY * _profile(narrow), amount=SHOULDER_HEIGHT, dir=(0, 0, 1))
    flare = extrude(
        Plane.XY.offset(SHOULDER_HEIGHT) * _profile(narrow),
        amount=FLARE_HEIGHT,
        dir=(0, 0, 1),
        taper=-FLARE_DEGREES,
    )
    top = SHOULDER_HEIGHT + FLARE_HEIGHT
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
    knob's segment into the socket's.
    """

    seam: float
    along_u: bool
    station: float
    additive = True
    grow = 0.0

    def shape(self, plate: Plate) -> Part:
        return self._placed(knob_solid(plate.thickness, self.grow))

    def _placed(self, solid: Part) -> Part:
        # (across, along, w) -> the plate's (u, v, w).
        if self.along_u:
            frame = Plane(origin=(self.seam, self.station, 0), x_dir=(1, 0, 0), z_dir=(0, 0, 1))
        else:
            frame = Plane(origin=(self.station, self.seam, 0), x_dir=(0, 1, 0), z_dir=(0, 0, 1))
        return frame * solid

    def extent(self, plate: Plate) -> tuple[tuple[float, float, float, float] | None, tuple[float, float]]:
        half = max(HEAD_RADIUS, NECK / 2) + self.grow
        a0, a1 = self.seam - 1.0, self.seam + REACH + self.grow
        b0, b1 = self.station - half, self.station + half
        region = (a0, b0, a1, b1) if self.along_u else (b0, a0, b1, a1)
        return region, (0.0, plate.thickness)


@dataclass
class PuzzleRootRelief(PuzzleKnob):
    """Mouse ears in the knob segment's edge at the knob's root, where the socket's jaws' corners sit."""

    additive = False

    def shape(self, plate: Plate) -> Part:
        ears = _ears(root_ear_centres(), plate.thickness)
        if self.along_u:
            frame = Plane(origin=(self.seam, self.station, 0), x_dir=(1, 0, 0), z_dir=(0, 0, 1))
        else:
            frame = Plane(origin=(self.station, self.seam, 0), x_dir=(0, 1, 0), z_dir=(0, 0, 1))
        return frame * ears


@dataclass
class PuzzleSocket(PuzzleKnob):
    """The knob's socket, cut into the seam's high segment (its seam line is that plate's u or v = 0)."""

    additive = False
    grow = CLEARANCE

    def grown(self, plate: Plate, by: float) -> Part:
        # OCCT's offset gives a null shape on the socket's shoulder and flare: grow its outline instead, which
        # keeps the narrow lower part and the flare exactly.
        return self._placed(knob_solid(plate.thickness, self.grow + by))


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
