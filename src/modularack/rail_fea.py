# SPDX-License-Identifier: AGPL-3.0-or-later
"""FEA of the jigsaw joints in server rails and shelf beams (`servers`): the knob and its socket's jaws.

A rail is a simply supported beam carrying half the server as a point load at mid-span, at its longest span
(worse than the server's spread weight, and worse than at any real joint, which sits off mid-span). A shelf
beam carries its share of the shelf's rated load as a point load at its centre, where its seam is. At a seam
the butting ends bear about the top (the beam sags), and each knob's tension grows with its distance from
there, as a bolted flange's does (`servers.knob_demand`); the shear shares evenly.

Two solves per joint in CalculiX on the ears' pipeline, in the knob's own frame (across the seam, along it,
and up from the face the part prints on), stresses read in that print frame, at the demand itself, so the
factors are the margins (as `puzzle_fea`, whose head-bearing faces this reuses):

- **knob**: a slice of the knob's segment around its most loaded knob, held at the slice's far cut, the
  socket's jaws pulling on the back of its head;
- **jaws**: a slice of the socket's segment around that socket, held at its far cut, the head bearing on the
  jaws the other way.
"""

from __future__ import annotations

import argparse
import tempfile
from dataclasses import dataclass
from pathlib import Path

from build123d import Box, Part, Pos, export_step

from . import puzzle
from .fea import EarProblem, EarResult, _mesh, _summarise, solve_calculix
from .joint_fea import JOINT_MESH_SIZE, JOINT_PEAK_VOLUME, ON_SURFACE
from .puzzle_fea import SLICE, _head_back
from .servers import BEAM_THICKNESS, GRAVITY, Sacrifice, ServerRails, knob_demand


@dataclass(frozen=True)
class SeamDemand:
    """One jigsaw seam's worst knob: its tension and shear, the plastic's thickness, and how far the web (or
    beam) reaches below and above the knob's centre."""

    name: str
    tension_n: float
    shear_n: float
    thickness: float
    below: float
    above: float


@dataclass(frozen=True)
class SeamResult:
    demand: SeamDemand
    part: str
    """knob or jaws"""
    result: EarResult

    @property
    def factor(self) -> float:
        """The margin at the demand (x2 passes, as for the ears)."""
        return min(self.result.in_layer_factor, self.result.interlayer_factor)


def rail_demand(sacrifice: Sacrifice) -> SeamDemand:
    g = ServerRails(sacrifice=sacrifice).layout
    load = g.server.mass * 1000 * GRAVITY / 2
    stations = g.knob_stations()
    tension, shear = knob_demand(stations, g.top, load * g.span[1] / 4, load / 2)
    worst = min(stations)
    return SeamDemand(f"rail {sacrifice.value}", tension, shear, g.thickness, worst - g.bottom, g.top - worst)


def shelf_demand() -> SeamDemand:
    """A beam at the shelf's rated load (`ShelfLayout.capacity`, its x2 rating), shared evenly by its beams."""
    shelf = ServerRails(shelf=True).shelf
    load = shelf.capacity() * 1000 * GRAVITY / len(shelf.beams())
    span = shelf.beam_span[1] - shelf.beam_span[0]
    z0, z1 = shelf.beam_z
    stations = shelf.knob_stations()
    tension, shear = knob_demand(stations, z1, load * span / 4, load / 2)
    worst = min(stations)
    return SeamDemand("shelf beam", tension, shear, BEAM_THICKNESS, worst - z0, z1 - worst)


def _box(u0: float, v0: float, w0: float, u1: float, v1: float, w1: float) -> Part:
    return Pos((u0 + u1) / 2, (v0 + v1) / 2, (w0 + w1) / 2) * Box(u1 - u0, v1 - v0, w1 - w0)


def _window(need: SeamDemand) -> tuple[float, float]:
    half = puzzle.PITCH / 2
    return -min(half, need.below), min(half, need.above)


def _problem(need: SeamDemand, part: str, work: Path) -> EarProblem:
    t = need.thickness
    v0, v1 = _window(need)
    if part == "knob":
        solid = _box(-SLICE, v0, 0, 0, v1, t) + puzzle.knob_solid(t)
        solid -= puzzle._ears(puzzle.root_ear_centres(), t)
        grow, sign = 0.0, 1.0
    else:
        solid = _box(0, v0, 0, SLICE, v1, t) - puzzle.knob_solid(t, puzzle.CLEARANCE)
        grow, sign = puzzle.CLEARANCE, -1.0
    export_step(solid, work / "part.step")
    nodes, elements, _ = _mesh(work / "part.step", work, JOINT_MESH_SIZE)
    bearing = [n for n, (u, v, w) in nodes.items() if _head_back((u, v, w), u, v, grow)]
    far = -SLICE if part == "knob" else SLICE
    fixed = [n for n, (u, _, _) in nodes.items() if abs(u - far) < ON_SURFACE]
    if not bearing:
        raise ValueError(f"No nodes on the {part}'s bearing faces")
    # The socket holds the head back against the pull (+across on the head), with the shear along the seam.
    force = (sign * need.tension_n, sign * need.shear_n, 0.0)
    return EarProblem(
        nodes, elements, fixed, [(bearing, force)], need.tension_n, 0.0, layer_axis=2, peak_volume=JOINT_PEAK_VOLUME
    )


def analyse_seam(need: SeamDemand) -> list[SeamResult]:
    results = []
    for part in ("knob", "jaws"):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            problem = _problem(need, part, work)
            displacement, stresses = solve_calculix(problem, work)
            summary = _summarise(f"{need.name} {part}", problem, displacement, stresses)
            results.append(SeamResult(need, part, summary))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="FEA of the server rails' and shelf beams' jigsaw joints")
    parser.parse_args()
    print(f"{'seam':12} {'part':5} {'tension N':>9} {'shear N':>8} {'MPa':>6} {'across':>7} {'factor':>7}")
    for need in [rail_demand(s) for s in Sacrifice] + [shelf_demand()]:
        for r in analyse_seam(need):
            e = r.result
            across = max(e.across_layer_tension, e.interlayer_shear, e.interlayer_combined)
            print(
                f"{need.name:12} {r.part:5} {need.tension_n:9.0f} {need.shear_n:8.0f} {e.in_layer:6.2f} "
                f"{across:7.2f} {r.factor:7.1f}"
            )


if __name__ == "__main__":
    main()
