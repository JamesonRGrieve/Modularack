# SPDX-License-Identifier: AGPL-3.0-or-later
"""Patterned grilles cut through flat-printed plates: honeycomb or Voronoi cells over a rectangle.

The operator chose the bed sheet for the fronts' finish (a textured PEI sheet, matte) with labels and
patterned grilles modelled here, 2026-12-04. Every cell is a vertical prism through the plate, so a grille
prints without supports, and the webs between cells run in the plate's plane. `WEB` is three 0.45 mm lines.

Voronoi cells come from a jittered grid of seeds relaxed a few times (Lloyd), so they stay about `CELL`
across: even webs, no slivers. Each cell is the box clipped by its neighbours' bisectors (no SciPy needed).
The seed is fixed, so a design always builds the same.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import cast

import numpy as np
from build123d import HexLocations, Part, Polygon, Pos, Rectangle, RegularPolygon, Sketch, extrude, offset

from .plate import Feature, Plate

CELL = 6.0
"""A cell across its flats (honeycomb) or its typical width (Voronoi)."""
WEB = 1.35
LLOYD_ITERATIONS = 4
MIN_CELL_AREA = (CELL * 0.4) ** 2
"""Cells cut smaller than this by the grille's edge are dropped: they'd print as slivers."""


class GrillePattern(StrEnum):
    SLOTS = "slots"
    HEX = "hex"
    VORONOI = "voronoi"


def _hex_cells(width: float, height: float) -> Sketch:
    pitch = CELL + WEB
    count = 2 * math.ceil(max(width, height) / pitch) + 2
    cells = Sketch() + [
        loc * RegularPolygon(CELL / math.sqrt(3), 6, major_radius=True)
        for loc in HexLocations(pitch / math.sqrt(3), count, count)
    ]
    return cast(Sketch, cells & Rectangle(width, height))


Point = tuple[float, float]


def _clip(polygon: list[Point], a: Point, b: Point) -> list[Point]:
    """The part of a convex polygon nearer seed `a` than seed `b` (Sutherland-Hodgman, one half-plane)."""
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    nx, ny = b[0] - a[0], b[1] - a[1]

    def inside(p: Point) -> bool:
        return (p[0] - mx) * nx + (p[1] - my) * ny <= 0

    out: list[Point] = []
    for k, current in enumerate(polygon):
        previous = polygon[k - 1]
        if inside(current) != inside(previous):
            dx, dy = current[0] - previous[0], current[1] - previous[1]
            t = ((mx - previous[0]) * nx + (my - previous[1]) * ny) / (dx * nx + dy * ny)
            out.append((previous[0] + t * dx, previous[1] + t * dy))
        if inside(current):
            out.append(current)
    return out


def _centroid(polygon: list[Point]) -> Point:
    area = cx = cy = 0.0
    for k, (x1, y1) in enumerate(polygon):
        x0, y0 = polygon[k - 1]
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    return cx / (3 * area), cy / (3 * area)


def _voronoi_cells(width: float, height: float, seed: int) -> Sketch:
    pitch = CELL + WEB
    rng = np.random.default_rng(seed)
    nx, ny = max(1, round(width / pitch)), max(1, round(height / pitch))
    seeds: list[Point] = [
        (
            (i + 0.5 + float(rng.uniform(-0.35, 0.35))) * width / nx,
            (j + 0.5 + float(rng.uniform(-0.35, 0.35))) * height / ny,
        )
        for i in range(nx)
        for j in range(ny)
    ]
    box: list[Point] = [(0.0, 0.0), (width, 0.0), (width, height), (0.0, height)]
    reach = 3 * pitch

    def cells(points: list[Point]) -> list[list[Point]]:
        found = []
        for a in points:
            cell = box
            for b in points:
                if b is not a and abs(b[0] - a[0]) < reach and abs(b[1] - a[1]) < reach:
                    cell = _clip(cell, a, b)
            found.append(cell)
        return found

    for _ in range(LLOYD_ITERATIONS):
        seeds = [_centroid(cell) for cell in cells(seeds)]
    sketch = Sketch()
    for cell in cells(seeds):
        outline = Polygon(*[(x - width / 2, y - height / 2) for x, y in cell], align=None)
        shrunk = offset(outline, -WEB / 2)
        if shrunk.area >= MIN_CELL_AREA:
            sketch += shrunk
    return sketch


@dataclass
class Grille(Feature):
    """Cells through the plate over the rectangle (u0, v0)-(u1, v1), on a plate printed flat."""

    u0: float
    v0: float
    u1: float
    v1: float
    pattern: GrillePattern = GrillePattern.HEX
    seed: int = 1

    def shape(self, plate: Plate) -> Part:
        if plate.print_up is not None:
            raise ValueError(f"{plate.name}: grilles go in plates printed flat")
        width, height = self.u1 - self.u0, self.v1 - self.v0
        if self.pattern is GrillePattern.VORONOI:
            cells = _voronoi_cells(width, height, self.seed)
        elif self.pattern is GrillePattern.HEX:
            cells = _hex_cells(width, height)
        else:
            raise ValueError("Slots are plain RectCuts, not a Grille")
        centre = Pos((self.u0 + self.u1) / 2, (self.v0 + self.v1) / 2, -1)
        return centre * extrude(cells, amount=plate.thickness + 2)

    def extent(self, plate: Plate) -> tuple[tuple[float, float, float, float] | None, tuple[float, float]]:
        return (self.u0, self.v0, self.u1, self.v1), (-1.0, plate.thickness + 1)


def open_fraction(plate: Plate, feature: Grille) -> float:
    """How much of the grille's rectangle is open: its airflow against a plain hole that size."""
    cut = feature.shape(plate)
    area = sum(f.area for f in cut.faces() if abs(f.normal_at().Z) > 0.99) / 2
    return area / ((feature.u1 - feature.u0) * (feature.v1 - feature.v0))
