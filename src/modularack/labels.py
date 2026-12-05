# SPDX-License-Identifier: AGPL-3.0-or-later
"""Labels recessed into a plate's bed face: drive-bay numbers, rack units, airflow arrows.

The fronts print face down on a textured sheet (operator, 2026-12-04), so their outer face is the bed
face. A label is text cut `DEPTH` into it, two layers: each stroke's roof is a short flat bridge, narrow
enough to print without support (`printability.BRIDGE_WIDTH`). Seen from outside, the bed face's u axis
runs right to left, so the text is mirrored in the plate's frame to read the right way round.
"""

from __future__ import annotations

from dataclasses import dataclass

from build123d import Align, Part, Plane, Pos, Text, extrude, mirror

from .plate import Feature, Plate

DEPTH = 0.4
"""Two 0.2 mm layers."""
HEIGHT = 5.0
"""Cap height, mm: strokes stay well under the bridge width."""


@dataclass
class Label(Feature):
    """`text` centred at (u, v) on the plate's bed face, `height` tall, cut `DEPTH` in."""

    text: str
    u: float
    v: float
    height: float = HEIGHT
    outside_view: bool = True
    """Mirror so it reads from outside the bed face (a front printed face down)."""
    additive = False

    def shape(self, plate: Plate) -> Part:
        if plate.print_up is not None:
            raise ValueError(f"{plate.name}: labels go on the bed face of a plate printed flat")
        sketch = Text(self.text, font_size=self.height, align=(Align.CENTER, Align.CENTER))
        if self.outside_view:
            sketch = mirror(sketch, Plane.YZ)
        # From just below the bed up into the plate, so the cut opens cleanly on the bed face.
        return Pos(self.u, self.v, -0.5) * extrude(sketch, amount=DEPTH + 0.5)

    def extent(self, plate: Plate) -> tuple[tuple[float, float, float, float] | None, tuple[float, float]]:
        half_w = 0.65 * self.height * max(1, len(self.text)) / 2
        half_h = self.height * 0.7
        return (self.u - half_w, self.v - half_h, self.u + half_w, self.v + half_h), (-0.5, DEPTH)
