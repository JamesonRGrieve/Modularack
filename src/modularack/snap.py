# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tapered cantilever snaps: a module's side plates hold its face plate without screws.

A side plate's end butts against the mating plate (a face plate or a rear stop). Two slots, cut through the side
plate from that end, free an arm between them; the arm runs along the plate and tapers toward its free end, so it
bends evenly along its length (`arm_strain`). Its free end carries a tongue that reaches past the end into a
blind pocket in the face plate's back, so the front stays whole, with a tooth on its lower side. A notch in the
pocket's lower wall takes the tooth; the notch's ceiling, which the tooth's square back bears on, is a strip
narrow enough to bridge (`printability.BRIDGE_WIDTH`) as the face prints front down. The snaps keep
`EDGE_KEEP` clear of the side plate's top and bottom edges, where the floor, shelf and cover screw into it.

Everything bends in the side plate's own plane, so the arm's strain runs along its layers, and the side plate
prints flat with no overhang: the tongue and tooth are in its plane, the tooth's 45 degree lead-in included. To
assemble, push the side plate's end onto the mating plate: the tooth rides on the pocket's wall, bending the arm
up into its relief slot, then drops into the notch. To take it apart, lift the arm's end through the relief slot.
"""

from __future__ import annotations

from dataclasses import dataclass

from build123d import Box, Part, Plane, Polygon, Pos, Vector, extrude

from .plate import Feature, Plate

ARM_LENGTH = 25.0
"""The arm's free length, from the plate's end to its root."""
ARM_ROOT = 3.0
ARM_TIP = 2.0
"""The arm's width (in the plate's plane) at its root and at its free end: the taper evens out its strain."""
FREE_SLOT = 1.0
"""The slot on the tooth's side, which only has to free the arm."""
RELIEF = 2.5
"""The slot the arm bends up into as the tooth rides in: wider than the tooth."""
TOOTH = 1.2
"""How far the tooth stands below the tongue."""
TOOTH_FLAT = 1.0
TOOTH_LENGTH = TOOTH + TOOTH_FLAT
"""Along the tongue: the 45 degree lead-in, then the flat."""
POCKET_REACH = 4.0
"""How far the tongue reaches into the face plate's blind pocket."""
MIN_SKIN = 1.5
"""What a blind pocket leaves of the face plate in front of it."""
CLEARANCE = 0.25
EDGE_KEEP = 13.0
"""From a side plate's top and bottom edges to a snap's slots: an edge insert's room (its 5.7 mm bore, 4 mm relief
and 2 mm radius reach 11.75 mm in). A 1U module's side plates, about 28 mm tall, have no room left, so their face
plates keep edge screws (`fits`)."""
SPAN = FREE_SLOT + ARM_ROOT + RELIEF
"""The band of the side plate (in v) a snap takes, from the free slot's bottom to the relief slot's top."""
PLA_STRAIN_LIMIT = 0.02


def arm_strain() -> float:
    """Peak bending strain as the tooth rides in: 3 h d / (2 L^2) for a cantilever of depth h (the root's, an upper
    bound for a taper) bent through d."""
    return 3 * ARM_ROOT * TOOTH / (2 * ARM_LENGTH**2)


def _uv_prism(points: list[tuple[float, float]], w0: float, w1: float) -> Part:
    """A (u, v) polygon extruded across the plate from w0 to w1."""
    # Give the direction: a mirrored (clockwise) polygon's normal points the other way.
    return extrude(Plane.XY.offset(w0) * Polygon(*points, align=None), amount=w1 - w0, dir=(0, 0, 1))


@dataclass
class SnapArm(Feature):
    """The two slots, cut from the plate's end at u = `edge_u`, that free an arm whose lower edge is at v = `v0`.
    `inward` (+1 or -1) points from the end into the plate."""

    edge_u: float
    v0: float
    inward: float
    additive = False

    def _u(self, x: float) -> float:
        return self.edge_u + self.inward * x

    def shape(self, plate: Plate) -> Part:
        u, v, t = self._u, self.v0, plate.thickness
        free = [(u(-1.0), v - FREE_SLOT), (u(ARM_LENGTH), v - FREE_SLOT), (u(ARM_LENGTH), v), (u(-1.0), v)]
        # The relief slot follows the arm's tapered upper edge.
        relief = [
            (u(-1.0), v + ARM_TIP),
            (u(ARM_LENGTH), v + ARM_ROOT),
            (u(ARM_LENGTH), v + ARM_ROOT + RELIEF),
            (u(-1.0), v + ARM_TIP + RELIEF),
        ]
        return _uv_prism(free, -1.0, t + 1).fuse(_uv_prism(relief, -1.0, t + 1))

    def extent(self, plate: Plate) -> tuple[tuple[float, float, float, float] | None, tuple[float, float]]:
        u0, u1 = sorted((self._u(-1.0), self._u(ARM_LENGTH)))
        return (u0, self.v0 - FREE_SLOT, u1, self.v0 + SPAN - FREE_SLOT), (-1.0, plate.thickness + 1)


@dataclass
class SnapTongue(Feature):
    """The arm's tongue, reaching `reach` past the plate's end, and its tooth below."""

    edge_u: float
    v0: float
    inward: float
    reach: float
    additive = True

    def _u(self, x: float) -> float:
        return self.edge_u + self.inward * x

    def shape(self, plate: Plate) -> Part:
        u, v, r = self._u, self.v0, self.reach
        # Out from the end at x < 0; 0.5 back into the arm so the two fuse.
        tongue = [(u(-r), v), (u(-r), v + ARM_TIP), (u(0.5), v + ARM_TIP), (u(0.5), v)]
        tooth = [
            (u(-r), v + 0.01),
            (u(-r + TOOTH), v - TOOTH),
            (u(-r + TOOTH_LENGTH), v - TOOTH),
            (u(-r + TOOTH_LENGTH), v + 0.01),
        ]
        t = plate.thickness
        return _uv_prism(tongue, 0.0, t).fuse(_uv_prism(tooth, 0.0, t))

    def extent(self, plate: Plate) -> tuple[tuple[float, float, float, float] | None, tuple[float, float]]:
        u0, u1 = sorted((self._u(-self.reach), self._u(0.5)))
        return (u0, self.v0 - TOOTH, u1, self.v0 + ARM_TIP), (0.0, plate.thickness)


@dataclass
class SnapPocket(Feature):
    """In the face plate's top face (w = thickness), which the side plate's end butts against: the blind pocket for
    a tongue across u0..u1 whose lower edge is at v = `v0`, and the notch below it for the tooth."""

    u0: float
    u1: float
    v0: float
    additive = False

    def shape(self, plate: Plate) -> Part:
        c, t = CLEARANCE, plate.thickness
        a, b = self.u0 - c, self.u1 + c
        bottom = t - POCKET_REACH - c
        pocket = _box(a, self.v0 - c, b, self.v0 + ARM_TIP + c, bottom, t + 1)
        # The tooth's square back sits TOOTH_LENGTH short of the tongue's tip; the notch's ceiling, c above it.
        ceiling = t - (POCKET_REACH - TOOTH_LENGTH) + c
        notch = _box(a, self.v0 - TOOTH - c, b, self.v0, bottom, ceiling)
        return pocket.fuse(notch)

    def extent(self, plate: Plate) -> tuple[tuple[float, float, float, float] | None, tuple[float, float]]:
        c, t = CLEARANCE, plate.thickness
        return (self.u0 - c, self.v0 - TOOTH - c, self.u1 + c, self.v0 + ARM_TIP + c), (t - POCKET_REACH - c, t + 1)


def _box(u0: float, v0: float, u1: float, v1: float, w0: float, w1: float) -> Part:
    return Pos((u0 + u1) / 2, (v0 + v1) / 2, (w0 + w1) / 2) * Box(u1 - u0, v1 - v0, w1 - w0)


def snap(side: Plate, end: float, face: Plate, count: int = 1) -> int:
    """Up to `count` snaps (at least one) holding `side`'s end at u = `end` (0 or its length) against `face`, whose
    top face (w = thickness) it butts against; their v axes must run the same way. Each goes where neither plate
    has a feature, as near the middle of their shared height as it can. Returns how many went in."""
    inward = 1.0 if end < side.length / 2 else -1.0
    low, high, lift, across = _band(side, end, face)
    if high < low:
        raise ValueError(f"{side.name} is too short for a snap into {face.name}")
    placed: list[float] = []
    middle = (low + high) / 2
    candidates = sorted((low + 0.5 * i for i in range(int((high - low) / 0.5) + 1)), key=lambda v: abs(v - middle))
    for v in candidates:
        if len(placed) == count:
            break
        if any(abs(v - p) < SPAN + 4.0 for p in placed):
            continue
        arm = SnapArm(end, v, inward)
        tongue = SnapTongue(end, v, inward, POCKET_REACH)
        pocket = SnapPocket(across[0], across[1], v + lift)
        if any(_blocked(plate, feature) for plate, feature in ((side, arm), (side, tongue), (face, pocket))):
            continue
        side.add(arm)
        side.add(tongue)
        face.add(pocket)
        placed.append(v)
    if not placed:
        raise ValueError(f"no room for a snap between {side.name} and {face.name}")
    return len(placed)


def fits(side: Plate, end: float, face: Plate) -> bool:
    """Whether `side`'s end at u = `end` has room for a snap into `face` clear of its edges' inserts."""
    low, high, _, _ = _band(side, end, face)
    return low <= high


def _band(side: Plate, end: float, face: Plate) -> tuple[float, float, float, tuple[float, float]]:
    """The range of the arm's lower edge (side v) a snap may take, the side's v = 0 in the face's v, and the side
    plate's thickness across the face's u."""
    f, g = side.frame, face.frame
    if g.direction_to_local(f.v).Y < 0.999:
        raise ValueError(f"{side.name} and {face.name} don't share their v direction")
    if abs(g.to_local(f.to_rack(Vector(end, 0, 0))).Z - face.thickness) > 1e-6:
        raise ValueError(f"{side.name}'s end doesn't meet {face.name}'s top face")
    if face.thickness - POCKET_REACH - CLEARANCE < MIN_SKIN:
        raise ValueError(f"{face.name} is too thin for a snap's blind pocket")
    a, b = sorted(g.to_local(f.to_rack(Vector(end, 0, w))).X for w in (0.0, side.thickness))
    lift = g.to_local(f.to_rack(Vector(end, 0, 0))).Y
    low = max(EDGE_KEEP + FREE_SLOT, -lift + TOOTH + CLEARANCE + 2.0)
    high = min(side.width - EDGE_KEEP, face.width - lift - 2.0) - (ARM_ROOT + RELIEF)
    return low, high, lift, (a, b)


def _blocked(plate: Plate, feature: Feature) -> bool:
    region, (w0, w1) = feature.extent(plate)
    assert region is not None
    return plate.blocked(region, w0, w1)
