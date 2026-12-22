# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rear supports: in a four-post rack, carry the back of the chassis on the rear posts.

With its back held up, a chassis is no longer a cantilever from its front ears: the overturning moment
that limits every ear style goes away, leaving each end a share of the weight.

Each side has two arms, both flat plates beside the side wall, printed lying on their outer faces so
their bending runs along the layers:

- the front arm hangs on the wall by two tongues in pockets in the wall's outer face (open at its bottom
  edge, like a knee brace's socket), bearing up on the pockets' top faces;
- the rear arm overlaps it outboard and runs back to the rear post, where a rigid hook in every hole of
  its height seats behind the flange (push in, drop `HOOK_TRAVEL`, as the hook ears do) and its end face
  bears on the post: the post end carries the arm's bending on its own, as a couple between the face's top
  and the hooks;
- a tooth on the rear arm's inner face rides in a long slot through the front arm. It carries the weight
  across, and slides: the hooks place the rear arm and the wall's pockets place the front one, so the pair
  fits any depth in the range with nothing to set. The rear arm's own spring keeps the tooth in: flex its
  front end outboard to fit it or take it off.

`rack_depth` is the front posts' front face to the rear posts' front face; the rear posts' mounting face
is taken to face the chassis. Both arms fit from the rear or side once the chassis is in.
"""

from __future__ import annotations

from dataclasses import dataclass

from build123d import Box, Face, Location, Part, Plane, Pos, Vector, Wire, extrude

from .component import Component
from .hooks import FLANGE_GAP, HOOK_DROP, HOOK_PEG_HEIGHT, SQUARE_HOLE
from .layout import Panel
from .plate import edge_pocket
from .standards import PANEL_HEIGHT_DEDUCTION, RACK_UNIT, U_HOLE_OFFSETS

ARM_THICKNESS = 6.0
ARM_CLEARANCE = 0.3
WALL_GAP = 0.5
"""Between the wall's outer face and the front arm."""
TONGUE_DEPTH = 4.0
TONGUE_LENGTH = 16.0
TONGUE_HEIGHT = 12.0
TONGUE_SPACING = 80.0
"""Between the front arm's two tongues."""
TONGUE_CLEARANCE = 0.2
TOOTH_LENGTH = 24.0
"""The rear arm's tooth, along the rack."""
TOOTH_HEIGHT = 6.0
SLOT_MARGIN = 4.0
"""Solid arm left at each end of the slot."""
TOOTH_SHORT = 0.3
"""The tooth stops this far inside the front arm's inner face, clear of the wall."""
SLOT_CLEARANCE = 0.2
OVERLAP = 90.0
"""The arms' shortest overlap."""
PEG_WIDTH = 6.0
HOOK_LIP = 2.5
"""A hook's lip behind the flange, along the rack."""
REAR_BLOCK = 12.0
"""The rear arm's end block, which carries the pegs, along the rack."""
MAX_ARM = 235.0
"""The longest arm the bed takes, lying flat."""
FRONT_POST_CLEARANCE = 100.0
"""The arms stay this far behind the ears' front face, clear of the front posts' depth."""
TOP_MARGIN = 2.0
"""The arms stop this far under the chassis's top."""


def _box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> Part:
    (x0, x1), (y0, y1), (z0, z1) = sorted((x0, x1)), sorted((y0, y1)), sorted((z0, z1))
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def _lying(side: float) -> Location:
    """Print frame for an arm lying on its outer face: inboard is up."""
    return Location(Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, -side, 0))).inverse()


@dataclass(frozen=True)
class RearLayout:
    """Where one side's arms go, in the rack frame (x rearward from the ears' front face, y across, z up)."""

    side: float
    """+1 on the left, -1 on the right."""
    wall_face_y: float
    hole_y: float
    floor_top: float
    top: float
    tongues: tuple[float, float]
    """The rack x of the front arm's two tongues."""
    post_face: tuple[float, float]
    """The rear posts' front face at the shortest and longest rack depth; the parts are placed at the shortest."""

    def y(self, inner: float, outer: float) -> tuple[float, float]:
        return self.wall_face_y + self.side * inner, self.wall_face_y + self.side * outer

    @property
    def front_y(self) -> tuple[float, float]:
        return self.y(WALL_GAP, WALL_GAP + ARM_THICKNESS)

    @property
    def rear_y(self) -> tuple[float, float]:
        start = WALL_GAP + ARM_THICKNESS + ARM_CLEARANCE
        return self.y(start, start + ARM_THICKNESS)

    @property
    def span(self) -> float:
        return self.post_face[1] - self.post_face[0]

    @property
    def rear_length(self) -> float:
        """Long enough to overlap the front arm by OVERLAP at the longest depth."""
        return REAR_BLOCK + OVERLAP + self.span

    @property
    def front_end(self) -> float:
        """The front arm's rear end: overlapping the rear arm by OVERLAP at the longest depth."""
        return self.post_face[1] - REAR_BLOCK - (self.rear_length - REAR_BLOCK - OVERLAP)

    @property
    def front_start(self) -> float:
        """Ahead of its front tongue, or further forward if the slot needs the room."""
        slot = TOOTH_LENGTH + self.span + 2 * SLOT_CLEARANCE
        return min(min(self.tongues) - TONGUE_LENGTH / 2, self.front_end - SLOT_MARGIN - slot - SLOT_MARGIN)

    def tooth(self) -> tuple[float, float]:
        """The rear arm's tooth, rack x, at the shortest depth: at the front of the slot, which runs back to
        SLOT_MARGIN short of the front arm's end."""
        start = self.front_end - SLOT_MARGIN - SLOT_CLEARANCE - self.span - TOOTH_LENGTH
        return start, start + TOOTH_LENGTH

    def slot(self) -> tuple[float, float]:
        """The front arm's slot, rack x: the tooth's run from the shortest depth to the longest."""
        a, b = self.tooth()
        return a - SLOT_CLEARANCE, b + self.span + SLOT_CLEARANCE

    @property
    def mid(self) -> float:
        return (self.floor_top + self.top) / 2

    def hole_heights(self) -> list[float]:
        """Every rack hole within the arms' height."""
        heights = []
        unit = 0
        while unit * RACK_UNIT < self.top:
            for offset in U_HOLE_OFFSETS:
                z = unit * RACK_UNIT + offset - PANEL_HEIGHT_DEDUCTION / 2
                if self.floor_top + 0.5 <= z - SQUARE_HOLE / 2 and z + SQUARE_HOLE / 2 <= self.top:
                    heights.append(z)
            unit += 1
        return heights

    def check(self) -> None:
        """Both arms must fit the bed, and the rear arm must clear the front arm's tongues."""
        front = self.front_end - self.front_start
        if front > MAX_ARM or self.rear_length > MAX_ARM:
            raise ValueError(
                f"Rear support arms of {front:.0f} and {self.rear_length:.0f} mm don't fit the bed "
                f"(max {MAX_ARM:.0f}): narrow the rack-depth range"
            )
        if min(self.post_face[0] - self.rear_length, self.front_start) < FRONT_POST_CLEARANCE:
            raise ValueError("The rear support's arm would reach forward into the front posts")
        if self.post_face[0] - REAR_BLOCK < self.front_start + 2 * TOOTH_LENGTH:
            raise ValueError("The rack's rear posts are too close to the chassis for a rear support")
        if self.tooth()[0] < self.post_face[0] - self.rear_length + SLOT_MARGIN:
            raise ValueError("The rear support's tooth would sit off the front of its rear arm")
        if self.mid - TOOTH_HEIGHT / 2 - SLOT_CLEARANCE < self.floor_top + TONGUE_HEIGHT + 2:
            raise ValueError("The chassis is too low for the rear support's slot above its tongues")
        if not self.hole_heights():
            raise ValueError("A rear support needs at least one rack hole within the chassis's height")
        if max(self.tongues) + TONGUE_LENGTH / 2 > self.front_end:
            raise ValueError(
                "The chassis reaches past the rear support's shortest rack depth: its rear tongue would hang "
                "off the front arm (start the rack-depth range deeper)"
            )


class RearArm(Component):
    """One of a side's two arms, built in the rack frame at the rack's shortest depth."""

    def __init__(self, name: str, layout: RearLayout, rear: bool) -> None:
        super().__init__(name)
        self.layout, self.rear = layout, rear
        self.print_location = _lying(layout.side)

    def solids(self) -> dict[str, Part]:
        return {"part": self._rear() if self.rear else self._front()}

    def _front(self) -> Part:
        g = self.layout
        y0, y1 = g.front_y
        arm = _box(g.front_start, g.front_end, y0, y1, g.floor_top + 0.5, g.top)
        top = g.floor_top + TONGUE_HEIGHT - TONGUE_CLEARANCE
        for x in g.tongues:
            # Into the wall's pocket, bearing on its top face.
            ty = g.y(-(TONGUE_DEPTH - TONGUE_CLEARANCE), WALL_GAP + 0.5)
            arm += _box(
                x - TONGUE_LENGTH / 2 + TONGUE_CLEARANCE,
                x + TONGUE_LENGTH / 2 - TONGUE_CLEARANCE,
                *ty,
                g.floor_top + 0.5,
                top,
            )
        a, b = g.slot()
        c = TOOTH_HEIGHT / 2 + SLOT_CLEARANCE
        lo, hi = sorted((y0, y1))
        return arm - _box(a, b, lo - 1, hi + 1, g.mid - c, g.mid + c)

    def _rear(self) -> Part:
        g = self.layout
        y0, y1 = g.rear_y
        face = g.post_face[0]
        arm = _box(face - g.rear_length, face, y0, y1, g.floor_top + 0.5, g.top)
        # The end block reaches inboard over the hole column; the hooks stand out of it into the post and
        # run out to the arm's outer face, so they print from the bed (their profile lies in the bed's plane).
        inner = g.y(WALL_GAP, 0.0)[0]
        arm += _box(face - REAR_BLOCK, face, inner, y1, g.floor_top + 0.5, g.top)
        for z in g.hole_heights():
            arm += _hook(face, z, (g.hole_y - g.side * PEG_WIDTH / 2, y1))
        # The tooth, from the arm's inner face into the front arm's slot.
        a, b = g.tooth()
        reach = g.y(TOOTH_SHORT + WALL_GAP, 0.0)[0]
        return arm + _box(a, b, y0, reach, g.mid - TOOTH_HEIGHT / 2, g.mid + TOOTH_HEIGHT / 2)


def _hook(face: float, hole_z: float, band: tuple[float, float]) -> Part:
    """A rigid hook, seated (`hooks.RackHook` in the rack frame): its peg rests on the hole's bottom edge and its
    lip drops `HOOK_DROP` behind the flange. Its (x, z) profile is extruded across `band`."""
    bottom = hole_z - SQUARE_HOLE / 2
    top, lip = bottom + HOOK_PEG_HEIGHT, bottom - HOOK_DROP
    catch = face + FLANGE_GAP
    profile = [(face - 0.5, top), (catch + HOOK_LIP, top), (catch + HOOK_LIP, lip), (catch, lip), (catch, bottom)]
    profile.append((face - 0.5, bottom))
    y0, y1 = sorted(band)
    face_ = Face(Wire.make_polygon([Vector(x, y0, z) for x, z in profile], close=True))
    return extrude(face_, amount=y1 - y0, dir=(0, 1, 0))


def tongue_spans(back: float) -> list[tuple[float, float]]:
    """Rack x spans of a side's two wall pockets (`pockets_for`) with the tongue's clearance, the front arm's
    tongues at `back` and TONGUE_SPACING ahead of it: a wall seam must stay off them."""
    half = TONGUE_LENGTH / 2 + TONGUE_CLEARANCE
    return [(x - half, x + half) for x in (back - TONGUE_SPACING, back)]


def pockets_for(wall: Panel, layout: RearLayout) -> None:
    """Cut the front arm's two pockets into the wall's outer face, open at its bottom edge."""
    for x in layout.tongues:
        local = wall.frame.to_local(Vector(x, 0, layout.floor_top))
        found = wall.segment_at(local.X, TONGUE_HEIGHT / 2)
        if found is None:
            raise ValueError(f"{wall.name}: a rear support pocket lands on a seam")
        plate, lu, _ = found
        plate.add(edge_pocket(plate, lu, TONGUE_LENGTH, TONGUE_HEIGHT, TONGUE_DEPTH))
