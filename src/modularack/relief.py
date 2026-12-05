# SPDX-License-Identifier: AGPL-3.0-or-later
"""Mouse-ear reliefs: small round cuts through the inside corners of anything that slides or seats.

Print fuzz and corner swell collect in inside corners, and the mating part's edge rides on them and binds
however much clearance the flats have (operator, 2026-12-04; CAD and 3D Design SOP, "Mouse-ear Reliefs on
Sliding and Seating Fits"). Each relief is centred on its corner, so it cuts `MOUSE_EAR` into both faces.
One running horizontally in the print gets a teardrop roof toward the print's up direction.
"""

from __future__ import annotations

from build123d import Part, Vector

from .plate import Plate, teardrop_prism

MOUSE_EAR = 0.5
"""Radius, mm: subtle, about a line width."""


def along_u(plate: Plate, corners: list[tuple[float, float]], u0: float, u1: float) -> Part:
    """Reliefs running along the plate's u from `u0` to `u1`, at these (v, w) corners of a profile."""
    up = plate.print_up if plate.print_up is not None else Vector(0, 0, 1)
    a, b = sorted((u0, u1))
    parts = [teardrop_prism(Vector(a, v, w), Vector(1, 0, 0), MOUSE_EAR, b - a, up) for v, w in corners]
    first, *rest = parts
    return first.fuse(*rest).clean() if rest else first
