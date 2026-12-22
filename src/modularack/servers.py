# SPDX-License-Identifier: AGPL-3.0-or-later
"""Printed rails and shelves for commercial servers in four-post square-hole racks (APC-style).

A rack server is about as wide as the rack opening (an R720 is 444 mm in a 450 mm opening), so there is
no room for a printed rail beside it. Each rail is instead an L: an upright web outboard of the opening,
running between the front and rear posts, and a ledge reaching in under the server's side edge. The
server sits on the two ledges, against a lip at their rear; its own ears stop it at the front.

`Sacrifice.UNIT` gives the rail the whole U below the server: the ledge's top is that U's top, the web
is a deep beam, and the server's ears stay on the EIA hole pattern. `Sacrifice.HOLE` keeps the rail
within the server's own units and raises the server `HOLE_LIFT` (about a square hole's worth) onto the
ledge instead; its ears then sit off the hole pattern.

A rail is longer than the bed, so it prints as full-thickness segments butted end to end (each lying on
its outer face, so bending runs along the layers). A fixed joint is a jigsaw in the web itself, the panel
seams' knob (`puzzle`) through the web's thickness: the knobs carry the bending couple's tension in the
layers' plane, and the butting ends bear its compression. A knob belongs to the joint's rear segment and
points forward, so the end segments go into their posts first and each middle one drops in sideways, from
the front; a clip dropped over the web's top across the butt keeps the two from parting sideways, and lifts
off. The joint nearest the rear (where bending is smallest) sets the length: a splice plate on the web's outer
face carries rows of teeth into a toothed rack of slots through the segments' web, `RACK_PITCH` apart, so the
rail sets in steps; a latch dropped over the web's top at each end of the plate holds its teeth in, and lifts
off. The front end plate bears on its post's inner face; the rear one is up to a step short of its post, and a
printed wedge dropped into a pocket in its rear face fills the gap: it is thicker at the top, so it settles
until it is tight, and its slope is shallow enough to lock. End plates hang on the posts with a peg through
every square hole below the wedge's pocket.

`shelf=True` adds cross-beams hung on the ledges and deck plates on them, for gear that isn't rack-mounted
(it needs `Sacrifice.UNIT`: the beams hang in the sacrificed U). Each beam is two halves joined at the middle
by the same jigsaw, the right half's knobs in the left's sockets, with a clip sunk flush in the beam's top.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from enum import StrEnum

from build123d import Box, Face, Location, Part, Plane, Vector, Wire, extrude

from . import puzzle
from .component import Component
from .hooks import HOOK_VERTICAL_CLEARANCE, SQUARE_HOLE
from .layout import DEFAULT_BED, Bed
from .standards import RACK_19_INCH, RACK_UNIT, U_HOLE_OFFSETS, RackStandard

GRAVITY = 9.81e-3
"""N per g."""


@dataclass(frozen=True)
class ServerSpec:
    """A rack server's body (not its ears or bezel) and the most it weighs."""

    name: str
    units: int
    width: float
    height: float
    depth: float
    mass: float
    """kg, fully populated."""


DELL_R720 = ServerSpec("Dell PowerEdge R720", 2, 444.0, 87.3, 683.7, 29.5)
"""Dell R720 Getting Started Guide / Technical Guide: 87.3 x 444 mm, 755.8 mm deep with bezel (683.7 without),
29.5 kg with 2.5 in drives (the heavier of its two maximums)."""


class Sacrifice(StrEnum):
    UNIT = "unit"
    """The rail takes the whole U below the server: deepest beam, ears stay on the hole pattern."""
    HOLE = "hole"
    """The rail stays in the server's units; the server rides HOLE_LIFT high on the ledge."""


WEB_THICKNESS = 12.0
RAIL_GAP = 1.0
"""Between the rack opening's edge and the web."""
LEDGE_REACH = 14.0
"""How far the ledge reaches in under the server, beyond the opening's edge."""
LEDGE_THICKNESS = 10.0
HOLE_LIFT = 12.0
"""Sacrifice.HOLE: the ledge's top above the server's U boundary."""
WEB_TOP_MARGIN = 6.0
"""The web stops this far under the server's top."""
LIP_HEIGHT = 8.0
LIP_LENGTH = 8.0
END_THICKNESS = 10.0
FLANGE_THICKNESS = 2.66
"""The thickest (12 gauge) post flange: pegs reach through it."""
PEG_WIDTH = 6.0
PEG_PROUD = 1.0
SEGMENT_MAX = 230.0
"""Longest segment the bed takes lying flat, with a margin."""
ENGAGE = 45.0
"""How far the splice plate reaches forward of the adjusting joint's butt."""
SPLICE_THICKNESS = 6.0
SPLICE_GAP = 0.3
ROW_INSET = 10.0
"""The tooth rows' centres sit this far inside the web's top and bottom."""
RACK_PITCH = 6.0
"""The step the rail's length sets in; the wedge takes up the rest."""
TOOTH_WIDTH = 3.0
"""Along the rail."""
TOOTH_HEIGHT = 16.0
TOOTH_REACH = 8.0
"""How far a tooth reaches into the web, past the splice gap."""
TOOTH_CLEARANCE = 0.2
TEETH = 6
"""Teeth in each row, at each end of the plate."""
TOOTH_FIRST = 8.0
"""From the butt to the nearest tooth's centre, either side."""
PLATE_TAIL = 6.0
"""The plate past its last tooth."""
WEDGE_SLOPE = 0.25
"""The wedge's taper, across per height: under about 14 degrees, so friction holds it."""
WEDGE_HEIGHT = 16.0
WEDGE_FLOOR = 2.0
"""The pocket's depth at its bottom."""
WEDGE_WALL = 2.0
"""Left outboard of the pocket; it opens on the web's inner face."""
WEDGE_CLEARANCE = 0.3
WEDGE_KEY = 2.0
"""The key on the wedge's front, and its groove in the pocket's floor: wide and deep. It holds the wedge
across the rail; narrow enough that the groove's roof bridges."""
KNOB_MARGIN = 8.0
"""From a web's (or beam's) top and bottom to the nearest knob's centre."""
CLIP_LENGTH = 30.0
"""A joint's clip along the rail, centred on the butt."""
CLIP_WALL = 2.0
CLIP_DEPTH = 15.0
"""How far a clip's legs reach down the web's faces."""
CLIP_CLEARANCE = 0.2
KNOB_EFFICIENCY = 0.17
"""The share of its neck's nominal tensile strength a jigsaw knob carries at x2: the socket holds only the head's
full-width upper part, so the knob also bends across its layers. From `rail_fea` (2026-12-08): 0.18 for a rail's
12 mm web and a shelf beam's 10 mm alike, taken a little lower."""


def _box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> Part:
    """A box with its position in its geometry (translate), not its location: Component.assemble sets each
    part's location, which would put a lone `Pos(...) * Box(...)` back at the origin."""
    (x0, x1), (y0, y1), (z0, z1) = sorted((x0, x1)), sorted((y0, y1)), sorted((z0, z1))
    return Box(x1 - x0, y1 - y0, z1 - z0).translate(Vector((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))


@dataclass(frozen=True)
class RailLayout:
    """One side's rail in the rack frame: x rearward from the front posts' front face, y across (the left
    rail at +y), z up from the bottom of the lowest unit the rail uses."""

    rack: RackStandard
    server: ServerSpec
    span: tuple[float, float]
    """Front posts' inner face to rear posts' inner face, shortest and longest; built at the shortest."""
    sacrifice: Sacrifice
    side: float

    @property
    def ledge_top(self) -> float:
        return RACK_UNIT if self.sacrifice is Sacrifice.UNIT else HOLE_LIFT

    @property
    def units(self) -> int:
        """Units the rail spans (the server's, plus the sacrificed one)."""
        return self.server.units + (1 if self.sacrifice is Sacrifice.UNIT else 0)

    @property
    def top(self) -> float:
        return self.ledge_top + self.server.height - WEB_TOP_MARGIN

    def y(self, inner: float, outer: float) -> tuple[float, float]:
        edge = self.rack.opening / 2
        return self.side * (edge + inner), self.side * (edge + outer)

    @property
    def web(self) -> tuple[float, float]:
        outer = max(RAIL_GAP + WEB_THICKNESS, self.rack.hole_spacing / 2 + PEG_WIDTH / 2 + 2 - self.rack.opening / 2)
        return self.y(RAIL_GAP, outer)

    @property
    def half(self) -> float:
        """The y splitting the web into its inner and outer halves, at the laps."""
        a, b = self.web
        return (a + b) / 2

    @property
    def front(self) -> float:
        return FLANGE_THICKNESS

    def rear(self, span: float) -> float:
        return FLANGE_THICKNESS + span

    @property
    def rows(self) -> tuple[float, float]:
        """The tooth rows, as far apart as the web allows and clear of the ledge (a slot under the ledge
        would end in a ceiling): below it in the sacrificed U, else just above it."""
        low = self.bottom + ROW_INSET if self.sacrifice is Sacrifice.UNIT else self.ledge_top + ROW_INSET
        return low, self.top - ROW_INSET

    @property
    def bottom(self) -> float:
        return 0.0 if self.sacrifice is Sacrifice.UNIT else self.ledge_top - LEDGE_THICKNESS

    @property
    def travel(self) -> float:
        return self.span[1] - self.span[0]

    def butts(self) -> list[float]:
        """Rack x of each butt joint at the shortest span; the last adjusts (near the rear, where the bending
        moment is smallest)."""
        reach = self.rear(self.span[0]) - self.front
        # A segment's knobs reach past its front butt: leave them room on the bed.
        count = math.ceil(reach / (SEGMENT_MAX - puzzle.REACH))
        return [self.front + reach * k / count for k in range(1, count)]

    def segments(self) -> list[tuple[float, float]]:
        bounds = [self.front, *self.butts(), self.rear(self.span[0])]
        return list(itertools.pairwise(bounds))

    def knob_stations(self) -> list[float]:
        """z of each knob along a fixed joint's butt, above and below the ledge, never beside it: a socket there
        would print under the ledge, and the ledge would stop its neighbour's knob lifting out inboard."""
        stations = []
        for z0, z1 in ((self.bottom, self.ledge_top - LEDGE_THICKNESS), (self.ledge_top, self.top)):
            if z1 - z0 >= 2 * KNOB_MARGIN:
                stations += [z0 + z for z in puzzle.stations(z1 - z0, KNOB_MARGIN, KNOB_MARGIN)]
        return stations

    @property
    def thickness(self) -> float:
        wi, wo = self.web
        return abs(wo - wi)

    def knob_frame(self, joint: int, z: float) -> Plane:
        """A fixed joint's knob frame: (across, along, w) = forward from the rear segment into the front one,
        up or down, and in from the web's outer face (the face the segments print on)."""
        _, wo = self.web
        return Plane(origin=(self.butts()[joint], wo, z), x_dir=(-1, 0, 0), z_dir=(0, -self.side, 0))

    @property
    def steps(self) -> int:
        """Rack steps the rail sets over: enough to cover its travel."""
        return math.ceil(self.travel / RACK_PITCH - 1e-9)

    def splice(self) -> tuple[float, float]:
        """The splice plate's rack x range at the shortest span."""
        butt = self.butts()[-1]
        return butt - ENGAGE, max(self.teeth("rear")) + TOOTH_WIDTH / 2 + PLATE_TAIL

    def is_vernier(self, joint: int) -> bool:
        """Whether a joint is the adjusting one."""
        return joint == len(self.butts()) - 1

    def splice_y(self) -> tuple[float, float]:
        _, wo = self.web
        return wo + self.side * SPLICE_GAP, wo + self.side * (SPLICE_GAP + SPLICE_THICKNESS)

    def teeth(self, end: str) -> list[float]:
        """Rack x of the plate's teeth at its front or rear end, at the shortest span. The front ones sit in
        the front segment's slots; at the shortest span the rear ones sit in the rear segment's last slots,
        and each longer step moves the rear segment back one slot."""
        butt = self.butts()[-1]
        if end == "front":
            return [butt - TOOTH_FIRST - k * RACK_PITCH for k in range(TEETH)]
        return [butt + TOOTH_FIRST + (self.steps + k) * RACK_PITCH for k in range(TEETH)]

    def slots(self, piece: str) -> list[float]:
        """Rack x of the slots through the front or rear segment's web, at the shortest span."""
        if piece == "front":
            return self.teeth("front")
        butt = self.butts()[-1]
        return [butt + TOOTH_FIRST + j * RACK_PITCH for j in range(TEETH + self.steps)]

    def setting(self, span: float) -> int:
        """The rack step for a post spacing: the longest rail that still fits, the wedge filling the rest."""
        return min(self.steps, math.floor((span - self.span[0]) / RACK_PITCH + 1e-9))

    @property
    def wedge_zone(self) -> tuple[float, float]:
        """z of the rear end plate's wedge pocket: room for the wedge to settle a whole step."""
        return self.top - WEDGE_HEIGHT - RACK_PITCH / WEDGE_SLOPE - 1.0, self.top

    def wedge_floor(self, z: float) -> float:
        """The pocket's depth into the rear end plate at height z: deeper towards the top."""
        return WEDGE_FLOOR + WEDGE_SLOPE * (z - self.wedge_zone[0])

    def wedge_y(self) -> tuple[float, float]:
        """y of the pocket: open on the web's inner face, a wall left outboard."""
        wi, wo = self.web
        return wi, wo - self.side * WEDGE_WALL

    def hole_heights(self, below: float = math.inf) -> list[float]:
        """Every rack hole within the web's height whose peg stays under `below`."""
        heights = []
        for unit in range(self.units + 1):
            for offset in U_HOLE_OFFSETS:
                z = unit * RACK_UNIT + offset
                if self.bottom + 1 <= z - SQUARE_HOLE / 2 and z + SQUARE_HOLE / 2 <= min(self.top, below) - 1:
                    heights.append(z)
        return heights

    def check(self) -> None:
        if self.server.width / 2 > self.rack.opening / 2:
            raise ValueError(f"{self.server.name} is wider than the {self.rack.name} opening")
        if self.server.width / 2 < self.rack.opening / 2 - LEDGE_REACH + 4:
            raise ValueError(f"The ledges would miss the {self.server.name}'s sides: it is too narrow for them")
        if self.span[1] < self.span[0]:
            raise ValueError(f"Rail span {self.span} runs backwards")
        x0, x1 = self.splice()
        if x1 - x0 > SEGMENT_MAX:
            limit = (SEGMENT_MAX - ENGAGE - TOOTH_FIRST - TEETH * RACK_PITCH - PLATE_TAIL) // RACK_PITCH * RACK_PITCH
            raise ValueError(f"A rail adjusts over {limit:.0f} mm at most; build a kit for your rack's span range")
        segs = self.segments()
        if max(self.slots("rear")) + RACK_PITCH > segs[-1][1] - END_THICKNESS - self.wedge_floor(self.top) - WEDGE_KEY:
            raise ValueError("The rail's rear segment is too short for its rack: narrow the span range")
        if min(self.slots("front")) - RACK_PITCH < segs[-2][0]:
            raise ValueError("The rail's segment ahead of the rack is too short for its teeth")
        if len(self.hole_heights(self.wedge_zone[0])) < 2:
            raise ValueError("The rail's rear end plate keeps fewer than two pegs under its wedge pocket")


class RailSegment(Component):
    """One segment of a rail, placed for the shortest span. At each lap the front segment keeps the web's
    outer half and the rear one its inner half with the ledge, so the web stays whole across the joint."""

    def __init__(self, name: str, layout: RailLayout, index: int) -> None:
        super().__init__(name)
        self.layout, self.index = layout, index
        # Lying on its outer face: inboard is up in the print.
        self.print_location = Location(Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, -layout.side, 0))).inverse()

    def solids(self) -> dict[str, Part]:
        g, k = self.layout, self.index
        segs = g.segments()
        x0, x1 = segs[k]
        wi, wo = g.web
        ledge_y = g.y(-LEDGE_REACH, RAIL_GAP)
        part = _box(x0, x1, wi, wo, g.bottom, g.top)
        part += _box(x0, x1, *ledge_y, g.ledge_top - LEDGE_THICKNESS, g.ledge_top)
        if k > 0:
            if g.is_vernier(k - 1):
                for x in g.slots("rear"):
                    part -= self._slots(x)
            else:
                for z in g.knob_stations():
                    frame = g.knob_frame(k - 1, z)
                    part += frame * puzzle.knob_solid(g.thickness)
                    part -= frame * puzzle._ears(puzzle.root_ear_centres(), g.thickness)
        if k < len(segs) - 1:
            if g.is_vernier(k):
                for x in g.slots("front"):
                    part -= self._slots(x)
            else:
                for z in g.knob_stations():
                    part -= g.knob_frame(k, z) * puzzle.knob_solid(g.thickness, puzzle.CLEARANCE)
        if k == 0:
            part += self._end(g.front, +1)
        if k == len(segs) - 1:
            rear = g.rear(g.span[0])
            part += self._end(rear, -1)
            lip_x = rear - END_THICKNESS
            part += _box(lip_x - LIP_LENGTH, lip_x, *ledge_y, g.ledge_top, g.ledge_top + LIP_HEIGHT)
            part -= _wedge(g, WEDGE_CLEARANCE, pocket=True)
        return {"part": part}

    def _slots(self, x: float) -> Part:
        """A slot through the web at each tooth row."""
        g = self.layout
        wi, wo = g.web
        w, h = TOOTH_WIDTH / 2 + TOOTH_CLEARANCE, TOOTH_HEIGHT / 2 + TOOTH_CLEARANCE
        low, high = (_box(x - w, x + w, wi - g.side, wo + g.side, z - h, z + h) for z in g.rows)
        return low + high

    def _end(self, face: float, inward: float) -> Part:
        """An end plate bearing on a post's inner face, with a peg through every square hole it spans. The
        rear one's pegs reach a step further, through the post however short of it the rail sets, and stop
        under its wedge pocket."""
        g = self.layout
        wi, wo = g.web
        plate = _box(face, face + inward * END_THICKNESS, wi, wo, g.bottom, g.top)
        hole_y = g.side * g.rack.hole_spacing / 2
        rear = inward < 0
        reach = FLANGE_THICKNESS + PEG_PROUD + (RACK_PITCH if rear else 0.0)
        for z in g.hole_heights(g.wedge_zone[0] if rear else math.inf):
            low = z - SQUARE_HOLE / 2
            peg_y = (hole_y - g.side * PEG_WIDTH / 2, wo)
            plate += _box(
                face + inward * 0.5,
                face - inward * reach,
                *peg_y,
                low,
                low + SQUARE_HOLE - HOOK_VERTICAL_CLEARANCE,
            )
        return plate


def _wedge(g: RailLayout, clearance: float, pocket: bool) -> Part:
    """The rear end plate's wedge pocket (`pocket`, grown by `clearance`), or the wedge itself seated for the
    shortest span (shrunk by it). Both are a profile in the rail's (x, z) plane run across the pocket's y, plus
    the key and its groove at the pocket's middle; the pocket runs out through the plate's top."""
    face = g.rear(g.span[0])
    z0, z1 = g.wedge_zone
    sign = 1.0 if pocket else -1.0
    c = -sign * clearance
    y_in, y_out = g.wedge_y()
    if pocket:
        bottom, top = z0, z1 + 1.0
        back = face + 1.0
        y_in -= g.side * 1.0
    else:
        # Seated for the shortest span, as high as it goes: each step longer, it settles 1 / WEDGE_SLOPE lower.
        top = z1
        bottom = top - WEDGE_HEIGHT
        back = face
        y_out -= g.side * clearance
    ya, yb = sorted((y_in, y_out))

    def floor(z: float, extra: float) -> float:
        return face - g.wedge_floor(z) - extra + c

    body = [(back, bottom), (floor(bottom, 0.0), bottom), (floor(top, 0.0), top), (back, top)]
    part = _xz_prism(body, ya, yb)
    mid, half = sum(g.wedge_y()) / 2, WEDGE_KEY / 2 - c
    key = [(floor(bottom, 0.0) + 0.1, bottom), (floor(bottom, WEDGE_KEY), bottom), (floor(top, WEDGE_KEY), top)]
    key.append((floor(top, 0.0) + 0.1, top))
    return part + _xz_prism(key, mid - half, mid + half)


def _xz_prism(profile: list[tuple[float, float]], y0: float, y1: float) -> Part:
    """An (x, z) profile run along y from y0 to y1."""
    face = Face(Wire.make_polygon([Vector(x, y0, z) for x, z in profile], close=True))
    return extrude(face, amount=y1 - y0, dir=(0, 1, 0))


class RailClip(Component):
    """A U dropped over the web's top across a fixed joint's butt, its legs down both faces: it keeps the
    segments from parting sideways, and lifts off. Printed upside down, on its top."""

    def __init__(self, name: str, layout: RailLayout, joint: int) -> None:
        super().__init__(name)
        self.layout, self.joint = layout, joint
        self.print_location = Location(Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, 0, -1))).inverse()

    def solids(self) -> dict[str, Part]:
        g = self.layout
        butt = g.butts()[self.joint]
        wi, wo = g.web
        c, t = CLIP_CLEARANCE, CLIP_WALL
        return {"part": _clip(butt, wi, wo, g.side, g.top, c, t)}


def _clip(centre: float, inner: float, outer: float, side: float, top: float, c: float, t: float) -> Part:
    """A U over a web from `inner` to `outer` (y, `side` pointing outboard), centred at x `centre`."""
    x0, x1 = centre - CLIP_LENGTH / 2, centre + CLIP_LENGTH / 2
    far_in, far_out = inner - side * (c + t), outer + side * (c + t)
    clip = _box(x0, x1, far_in, far_out, top + c, top + c + t)
    clip += _box(x0, x1, far_in, inner - side * c, top - CLIP_DEPTH, top + c)
    return clip + _box(x0, x1, outer + side * c, far_out, top - CLIP_DEPTH, top + c)


class SplicePlate(Component):
    """The plate on a rail's outer face that joins the two segments at the adjusting joint: rows of teeth at
    each end, into the segments' slots."""

    def __init__(self, name: str, layout: RailLayout, joint: int) -> None:
        super().__init__(name)
        self.layout, self.joint = layout, joint
        # Lying flat on its outer face.
        self.print_location = Location(Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, -layout.side, 0))).inverse()

    def solids(self) -> dict[str, Part]:
        g = self.layout
        x0, x1 = g.splice()
        y0, y1 = g.splice_y()
        plate = _box(x0, x1, y0, y1, g.bottom, g.top)
        _, wo = g.web
        tip = wo - g.side * TOOTH_REACH
        for x in g.teeth("front") + g.teeth("rear"):
            for z in g.rows:
                w, h = TOOTH_WIDTH / 2, TOOTH_HEIGHT / 2
                plate += _box(x - w, x + w, y0, tip, z - h, z + h)
        return {"part": plate}


class PlateLatch(Component):
    """A U dropped over the web's top and the splice plate at one end of the plate: it holds the plate's teeth
    in their slots, and lifts off. Printed upside down, on its top."""

    def __init__(self, name: str, layout: RailLayout, end: str) -> None:
        super().__init__(name)
        self.layout, self.end = layout, end
        self.print_location = Location(Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, 0, -1))).inverse()

    def solids(self) -> dict[str, Part]:
        g = self.layout
        teeth = g.teeth(self.end)
        wi, _ = g.web
        _, outer = g.splice_y()
        return {"part": _clip(sum(teeth) / len(teeth), wi, outer, g.side, g.top, CLIP_CLEARANCE, CLIP_WALL)}


class RailWedge(Component):
    """The wedge that fills the gap between the rear end plate and its post. Printed lying on its back."""

    def __init__(self, name: str, layout: RailLayout) -> None:
        super().__init__(name)
        self.layout = layout
        self.print_location = Location(Plane(origin=(0, 0, 0), x_dir=(0, 1, 0), z_dir=(-1, 0, 0))).inverse()

    def solids(self) -> dict[str, Part]:
        return {"part": _wedge(self.layout, WEDGE_CLEARANCE, pocket=False)}


@dataclass(frozen=True)
class Strength:
    """Closed-form margins for one rail carrying half the server (x2 is the target, on PLA's 51 MPa)."""

    bending: float
    teeth: float
    """The adjusting joint's teeth bending along the rail at their roots, or the web between their slots."""
    knobs: float
    """A fixed joint's most loaded knob's neck, in tension and shear."""
    deflection: float
    """mm at mid-span."""


def rail_strength(layout: RailLayout, strength: float = 51.0, modulus: float = 2300.0) -> Strength:
    """Half the server as a point load at mid-span (worse than its spread weight), the rail a simply
    supported beam at its longest span: bending in the splice plate, and the teeth (the joint's moment as a
    couple between the two tooth rows, each row's share split over its teeth, each tooth a cantilever loaded
    at the middle of its reach)."""
    load = layout.server.mass * 1000 * GRAVITY / 2
    span = layout.span[1]
    moment = load * span / 4
    height = layout.top - layout.bottom
    thickness = abs(layout.web[1] - layout.web[0])
    # At the adjusting joint the moment passes through the splice plate (the thinner part) and its teeth's couple.
    bending = moment / (SPLICE_THICKNESS * height**2 / 6)
    couple = moment / (layout.rows[1] - layout.rows[0])
    share = couple / TEETH
    root = share * (SPLICE_GAP + TOOTH_REACH / 2) / (TOOTH_HEIGHT * TOOTH_WIDTH**2 / 6)
    # The web between two slots: a bar built in above and below the slot, the tooth's share spread down it.
    land = RACK_PITCH - TOOTH_WIDTH - 2 * TOOTH_CLEARANCE
    slot = TOOTH_HEIGHT + 2 * TOOTH_CLEARANCE
    tooth = max(root, share * slot / 12 / (thickness * land**2 / 6))
    tension, shear = knob_demand(layout.knob_stations(), layout.top, moment, load / 2)
    neck = math.hypot(tension, shear) / (puzzle.NECK * thickness)
    second = thickness * height**3 / 12
    knobs = KNOB_EFFICIENCY * strength / neck
    return Strength(strength / bending, strength / tooth, knobs, load * span**3 / (48 * modulus * second))


def knob_demand(stations: list[float], pivot: float, moment: float, shear: float) -> tuple[float, float]:
    """The most loaded knob's tension and each knob's shear at a jigsaw butt: the butting ends bear about
    `pivot` (the top, for a sagging beam), and each knob's tension grows with its distance from it, as a
    bolted flange's do (`puzzle_fea`)."""
    arms = [abs(pivot - z) for z in stations]
    return moment * max(arms) / sum(a * a for a in arms), shear / len(stations)


class ServerRails(Component):
    """A pair of rails for one server in a four-post square-hole rack, with their latches and wedges."""

    def __init__(
        self,
        server: ServerSpec = DELL_R720,
        span: tuple[float, float] = (690.0, 750.0),
        sacrifice: Sacrifice = Sacrifice.UNIT,
        rack: RackStandard = RACK_19_INCH,
        bed: Bed = DEFAULT_BED,
        shelf: bool = False,
    ) -> None:
        super().__init__(f"rails_{server.name.split()[-1].lower()}_{sacrifice.value}")
        self.server, self.bed = server, bed
        for side_name, side in (("left", 1.0), ("right", -1.0)):
            layout = RailLayout(rack, server, span, sacrifice, side)
            layout.check()
            for k in range(len(layout.segments())):
                self.add_child(RailSegment(f"{self.name}_{side_name}_{k}", layout, k))
            for j in range(len(layout.butts())):
                if not layout.is_vernier(j):
                    self.add_child(RailClip(f"{self.name}_{side_name}_clip_{j}", layout, j))
                    continue
                self.add_child(SplicePlate(f"{self.name}_{side_name}_splice_{j}", layout, j))
                for end in ("front", "rear"):
                    self.add_child(PlateLatch(f"{self.name}_{side_name}_latch_{end}", layout, end))
            self.add_child(RailWedge(f"{self.name}_{side_name}_wedge", layout))
            self.layout = layout
        if shelf:
            if sacrifice is not Sacrifice.UNIT:
                raise ValueError("A shelf's beams hang in the sacrificed unit: use Sacrifice.UNIT")
            self.shelf = ShelfLayout(self.layout)
            for n, x in enumerate(self.shelf.beams()):
                for half, side_name in ((1.0, "left"), (-1.0, "right")):
                    self.add_child(ShelfBeam(f"{self.name}_beam_{n}_{side_name}", self.shelf, x, half))
                self.add_child(BeamClip(f"{self.name}_beam_{n}_clip", self.shelf, x))
            for n, tile in enumerate(deck_tiles(self.shelf, bed)):
                self.add_child(DeckPlate(f"{self.name}_deck_{n}", self.shelf, *tile))

    def solids(self) -> dict[str, Part]:
        return {}


BEAM_THICKNESS = 10.0
"""A shelf cross-beam, along the rack."""
BEAM_TAB = 6.0
"""A beam's end, over the ledge it sits on."""
BEAM_SPACING = 150.0
"""Most a deck plate spans between beams."""
DECK_THICKNESS = 6.0
STRENGTH_PLA = 51.0
SAFETY = 2.0


@dataclass(frozen=True)
class ShelfLayout:
    rails: RailLayout
    """The left rail's layout (the right mirrors it)."""

    @property
    def beam_span(self) -> tuple[float, float]:
        """y of a beam's ends: over each ledge, short of the webs."""
        edge = self.rails.rack.opening / 2
        return -(edge + RAIL_GAP - 0.5), edge + RAIL_GAP - 0.5

    @property
    def beam_z(self) -> tuple[float, float]:
        """A beam hangs in the sacrificed U; its notched ends sit on the ledges with BEAM_TAB of plastic
        above them, and the deck lies on its top."""
        return 0.5, self.rails.ledge_top + BEAM_TAB

    def beams(self) -> list[float]:
        g = self.rails
        x0, x1 = (
            g.front + END_THICKNESS + BEAM_THICKNESS,
            g.rear(g.span[0]) - END_THICKNESS - LIP_LENGTH - BEAM_THICKNESS,
        )
        count = math.ceil((x1 - x0) / BEAM_SPACING) + 1
        return [x0 + (x1 - x0) * k / (count - 1) for k in range(count)]

    def knob_stations(self) -> list[float]:
        """z of each knob along a beam's centre seam, below the clip's notch."""
        z0, z1 = self.beam_z
        top = z1 - CLIP_WALL - CLIP_CLEARANCE
        return [z0 + z for z in puzzle.stations(top - z0, KNOB_MARGIN, KNOB_MARGIN)]

    def knob_frame(self, x: float, z: float) -> Plane:
        """(across, along, w) = from the right half into the left, up or down, and forward from the beam's rear
        face (the face it prints on)."""
        return Plane(origin=(x + BEAM_THICKNESS, 0, z), x_dir=(0, 1, 0), z_dir=(-1, 0, 0))

    def capacity(self) -> float:
        """kg the shelf carries at x2: each beam a point load at its centre (worse than a spread load),
        limited by bending at its centre and its most loaded knob's neck (`knob_demand`, its shear left out:
        at the centre it is half the load, small beside the tension)."""
        z0, z1 = self.beam_z
        height, span = z1 - z0, self.beam_span[1] - self.beam_span[0]
        allow = STRENGTH_PLA / SAFETY
        unit, _ = knob_demand(self.knob_stations(), z1, 1.0, 0.0)
        knob = KNOB_EFFICIENCY * allow * puzzle.NECK * BEAM_THICKNESS
        moment = min(allow * BEAM_THICKNESS * height**2 / 6, knob / unit)
        per_beam = 4 * moment / span
        return len(self.beams()) * per_beam / (1000 * GRAVITY)


def deck_tiles(shelf: ShelfLayout, bed: Bed) -> list[tuple[float, float, float, float]]:
    """Deck plates: each spans between two neighbouring beams (held on both those edges) and, across the
    rack, a bed-sized share of the width between the webs."""
    edge = shelf.rails.rack.opening / 2 + RAIL_GAP - 0.5
    beams = shelf.beams()
    chunks = math.ceil(2 * edge / min(bed.usable_x, bed.usable_y))
    ys = [-edge + 2 * edge * k / chunks for k in range(chunks + 1)]
    tiles = []
    for n, (a, b) in enumerate(itertools.pairwise(beams)):
        # Neighbouring plates share a beam's top, half each; the end plates take the whole end beam.
        x0 = a if n == 0 else a + BEAM_THICKNESS / 2 + 0.25
        x1 = b + BEAM_THICKNESS if n == len(beams) - 2 else b + BEAM_THICKNESS / 2 - 0.25
        for y0, y1 in itertools.pairwise(ys):
            tiles.append((x0, x1, y0 + 0.25, y1 - 0.25))
    return tiles


class ShelfBeam(Component):
    """Half a cross-beam (`half` +1 left, -1 right): hangs from a ledge by its notched end."""

    def __init__(self, name: str, shelf: ShelfLayout, x: float, half: float) -> None:
        super().__init__(name)
        self.shelf, self.x, self.half = shelf, x, half
        # Lying on its rear face: forward is up.
        self.print_location = Location(Plane(origin=(0, 0, 0), x_dir=(0, 1, 0), z_dir=(-1, 0, 0))).inverse()

    def solids(self) -> dict[str, Part]:
        s, g = self.shelf, self.shelf.rails
        z0, z1 = s.beam_z
        end = s.beam_span[1] * self.half
        beam = _box(self.x, self.x + BEAM_THICKNESS, 0.0, end, z0, z1)
        # Its end sits on the ledge: cut away below the ledge's top over the ledge's width.
        ledge_inner = self.half * (g.rack.opening / 2 - LEDGE_REACH - 0.5)
        beam -= _box(self.x - 1, self.x + BEAM_THICKNESS + 1, ledge_inner, end + self.half, z0 - 1, g.ledge_top)
        t = BEAM_THICKNESS
        for z in s.knob_stations():
            frame = s.knob_frame(self.x, z)
            if self.half < 0:
                beam += frame * puzzle.knob_solid(t)
                beam -= frame * puzzle._ears(puzzle.root_ear_centres(), t)
            else:
                beam -= frame * puzzle.knob_solid(t, puzzle.CLEARANCE)
        # The clip's notch, so it sits flush under the deck.
        c, w = CLIP_CLEARANCE, CLIP_WALL
        notch = _box(self.x - 1, self.x + t + 1, -CLIP_LENGTH / 2 - c, CLIP_LENGTH / 2 + c, z1 - w - c, z1 + 1)
        return {"part": beam - notch}


class BeamClip(Component):
    """A U dropped over a beam's centre seam, sunk flush in its top, its legs down both faces: it keeps the
    halves from parting forward or back, and lifts off with the deck off. Printed upside down, on its top."""

    def __init__(self, name: str, shelf: ShelfLayout, x: float) -> None:
        super().__init__(name)
        self.shelf, self.x = shelf, x
        self.print_location = Location(Plane(origin=(0, 0, 0), x_dir=(0, 1, 0), z_dir=(0, 0, -1))).inverse()

    def solids(self) -> dict[str, Part]:
        _, z1 = self.shelf.beam_z
        c, w, t = CLIP_CLEARANCE, CLIP_WALL, BEAM_THICKNESS
        # Its top sits in the notch, flush with the beam's; its legs run down the beam's faces.
        y0, y1 = -CLIP_LENGTH / 2, CLIP_LENGTH / 2
        clip = _box(self.x - c - w, self.x + t + c + w, y0, y1, z1 - w, z1)
        for x0, x1 in ((self.x - c - w, self.x - c), (self.x + t + c, self.x + t + c + w)):
            clip += _box(x0, x1, y0, y1, z1 - w - CLIP_DEPTH, z1)
        return {"part": clip}


class DeckPlate(Component):
    """A deck plate lying across the beams, between the rails' webs."""

    def __init__(self, name: str, shelf: ShelfLayout, x0: float, x1: float, y0: float, y1: float) -> None:
        super().__init__(name)
        self.shelf, self.bounds = shelf, (x0, x1, y0, y1)

    def solids(self) -> dict[str, Part]:
        x0, x1, y0, y1 = self.bounds
        top = self.shelf.beam_z[1]
        return {"part": _box(x0, x1, y0, y1, top, top + DECK_THICKNESS)}


def rail_capacity(layout: RailLayout) -> float:
    """kg a pair of rails carries at x2: rail_strength's margins scale with the load."""
    margins = rail_strength(layout)
    return layout.server.mass * min(margins.bending, margins.teeth, margins.knobs) / SAFETY


def shelf_capacity(rails: ServerRails) -> float:
    """kg a shelf carries at x2: the weaker of its beams and the rails under them."""
    return min(rails.shelf.capacity(), rail_capacity(rails.layout))
