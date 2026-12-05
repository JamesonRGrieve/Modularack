# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every printable part of a design packed onto the fewest bed plates: the print count.

Parts arrive in their print orientation (`Component.printable_parts`), so each one's footprint is its
bounding box on the bed, and its height must fit under the gantry. Packing is first-fit decreasing onto
shelves: the largest parts go first, each turned so its long side runs along the bed's long side when it
fits that way, onto the first shelf of any plate with room, else a new shelf, else a new plate. That is
within a plate or so of optimal for rectangles this varied, and it is deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from build123d import Part

from .layout import Bed

GAP = 5.0
"""Space kept between parts on a plate (skirts, brims and easy removal)."""


@dataclass(frozen=True)
class Placed:
    name: str
    x: float
    y: float
    size_x: float
    size_y: float
    rotated: bool


@dataclass
class _Shelf:
    y: float
    depth: float
    used: float = 0.0


@dataclass
class BedPlate:
    shelves: list[_Shelf] = field(default_factory=list)
    parts: list[Placed] = field(default_factory=list)

    def top(self) -> float:
        return sum(s.depth + GAP for s in self.shelves)


def footprint(part: Part) -> tuple[float, float, float]:
    box = part.bounding_box()
    return box.size.X, box.size.Y, box.size.Z


def pack(parts: dict[str, Part], bed: Bed) -> list[BedPlate]:
    """The parts laid out on as few plates as first-fit decreasing finds. Raises if one can't fit alone."""
    long_side, short_side = max(bed.usable_x, bed.usable_y), min(bed.usable_x, bed.usable_y)
    sized = []
    for name, part in parts.items():
        a, b, height = footprint(part)
        if height > bed.z:
            raise ValueError(f"{name} is {height:.0f} mm tall; the bed takes {bed.z:.0f}")
        length, width = max(a, b), min(a, b)
        if length > long_side or width > short_side:
            raise ValueError(
                f"{name} ({length:.0f} x {width:.0f}) doesn't fit a {long_side:.0f} x {short_side:.0f} bed"
            )
        sized.append((name, length, width, a < b))
    sized.sort(key=lambda s: (s[1] * s[2], s[1]), reverse=True)
    plates: list[BedPlate] = []
    for name, length, width, turned in sized:
        placed = False
        for plate in plates:
            for shelf in plate.shelves:
                if width <= shelf.depth and shelf.used + length <= long_side:
                    plate.parts.append(Placed(name, shelf.used, shelf.y, length, width, turned))
                    shelf.used += length + GAP
                    placed = True
                    break
            if placed:
                break
            if plate.top() + width <= short_side:
                shelf = _Shelf(plate.top(), width, length + GAP)
                plate.shelves.append(shelf)
                plate.parts.append(Placed(name, 0.0, shelf.y, length, width, turned))
                placed = True
                break
        if not placed:
            plate = BedPlate([_Shelf(0.0, width, length + GAP)], [Placed(name, 0.0, 0.0, length, width, turned)])
            plates.append(plate)
    return plates


def describe(plates: list[BedPlate], bed: Bed) -> str:
    lines = [f"{len(plates)} plates on a {bed.x:.0f} x {bed.y:.0f} x {bed.z:.0f} bed", ""]
    for index, plate in enumerate(plates, 1):
        lines.append(f"plate {index}: " + ", ".join(p.name for p in plate.parts))
    return "\n".join(lines) + "\n"
