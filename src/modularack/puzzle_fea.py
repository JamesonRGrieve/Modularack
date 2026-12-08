# SPDX-License-Identifier: AGPL-3.0-or-later
"""FEA of the puzzle seam (`puzzle`) where it works hardest: the first seam behind the ear in a side wall.

Each side wall is a deep beam cantilevered from its ear, carrying half the chassis (`fea.wall_bending`).
At a seam the wall's moment and shear cross on the knobs. The butting edges bear in compression, so the
moment pivots about the wall's bottom (or top) edge and each knob's tension grows with its height over
that pivot, as a bolted flange's screws do (the ears' model). The shear shares evenly among the knobs.

Two solves in CalculiX on the ears' pipeline, stresses read in the print frame, at a reference load (the
solve is linear, so capacities scale):

- **knob**: a slice of the low segment around its most loaded knob, held at the slice's far cut. The
  socket's jaws bear on the back of the knob's head, where it widens past the neck.
- **jaws**: a slice of the high segment around that knob's socket, held at its far cut, with the head
  bearing on the jaws the other way.

A one-piece corner's first wall segment prints upright, so its seam's knobs are teardrops (`puzzle`): the
socket holds the head on its round back above and on its 45 degree flank below.
"""

from __future__ import annotations

import argparse
import math
import tempfile
from dataclasses import dataclass
from pathlib import Path

from build123d import Box, Part, Pos, export_step

from . import puzzle
from .chassis import EarStyle, RackChassis
from .fea import GRAVITY, EarProblem, _layer_axis, _mesh, _summarise, chassis_mass, solve_calculix
from .joint_fea import JOINT_MESH_SIZE, JOINT_PEAK_VOLUME, ON_SURFACE, REFERENCE_LOAD, JointResult
from .layout import SeamStyle
from .plate import Plate

SLICE = 15.0
"""How far each slice runs back from the seam into its segment."""


def _box(u0: float, v0: float, w0: float, u1: float, v1: float, w1: float) -> Part:
    return Pos((u0 + u1) / 2, (v0 + v1) / 2, (w0 + w1) / 2) * Box(u1 - u0, v1 - v0, w1 - w0)


@dataclass(frozen=True)
class KnobDemand:
    tension_n: float
    """Across the seam, on the most loaded knob."""
    shear_n: float
    """Along the seam (the wall's height), on each knob."""
    station: float
    low: Plate
    high: Plate
    down: int = 0
    """The knobs' `PuzzleKnob.down`: teardrops on an upright segment."""

    @property
    def resultant_n(self) -> float:
        return math.hypot(self.tension_n, self.shear_n)


def wall_demand(chassis: RackChassis) -> KnobDemand:
    """The first side-wall seam behind the ear: its moment and shear, and the most loaded knob."""
    wall = chassis.left_wall
    if not wall.seams_u:
        raise ValueError(f"{chassis.name}: the side wall has no seam")
    if wall.splice.style is not SeamStyle.PUZZLE:
        raise ValueError(f"{chassis.name}: its side walls' seams are screwed (puzzle_seams, screwed_wall_seams)")
    seam = wall.seams_u[0]
    load = chassis_mass(chassis) * GRAVITY / 2
    depth = wall.length
    # The wall's u runs back from the ear; take the seam's distance from whichever end the ear is at, the
    # worse of the two.
    reach = max(depth - seam, seam)
    moment = load * reach**2 / (2 * depth)
    shear = load * reach / depth
    low, high = wall.segments[(0, 0)], wall.segments[(1, 0)]
    knobs = [f for f in low.features if type(f) is puzzle.PuzzleKnob and f.along_u]
    stations = sorted(f.station for f in knobs)
    height = low.width
    worst = (0.0, stations[0])
    for levers in (list(stations), [height - s for s in stations]):
        total = sum(a * a for a in levers)
        for station, arm in zip(stations, levers, strict=True):
            tension = moment * arm / total
            if tension > worst[0]:
                worst = (tension, station)
    return KnobDemand(worst[0], shear / len(stations), worst[1], low, high, knobs[0].down)


def _direction(need: KnobDemand, sign: float) -> tuple[float, float, float]:
    r = need.resultant_n
    return (sign * REFERENCE_LOAD * need.tension_n / r, sign * REFERENCE_LOAD * need.shear_n / r, 0.0)


def _head_back(node: tuple[float, float, float], across: float, along: float, grow: float, down: int = 0) -> bool:
    """On the head's full-width faces that the socket holds against a pull: its round back (toward the knob's
    own segment), past the neck; on an upright knob, above the neck only, and the 45 degree flank below."""
    _, _, w = node
    if w < puzzle.SHOULDER_HEIGHT + puzzle.FLARE_HEIGHT - ON_SURFACE:
        return False
    a, b = across - puzzle.HEAD_OFFSET, along
    radius = puzzle.HEAD_RADIUS + grow
    back = abs(math.hypot(a, b) - radius) < ON_SURFACE and a < 0
    if not down:
        return back and abs(b) > puzzle.NECK / 2 + grow
    below = b * down
    if back and below < -(puzzle.NECK / 2 + grow):
        return True
    # The flank: below - a = radius * sqrt 2 (a from the head's centre), from the notch's apex to the tip.
    flank = abs(below - a - radius * math.sqrt(2)) / math.sqrt(2) < ON_SURFACE
    apex = puzzle.NECK / 2 + grow * math.sqrt(2)
    return flank and apex - ON_SURFACE <= below <= radius * math.sqrt(2) + ON_SURFACE


def knob_problem(need: KnobDemand, work: Path) -> EarProblem:
    plate, seam, station = need.low, need.low.length, need.station
    t = plate.thickness
    half = puzzle.PITCH / 2
    export_step(
        plate.body() & _box(seam - SLICE, station - half, -1, seam + puzzle.REACH + 1, station + half, t + 1),
        work / "part.step",
    )
    nodes, elements, _ = _mesh(work / "part.step", work, JOINT_MESH_SIZE)
    bearing = [n for n, (u, v, w) in nodes.items() if _head_back((u, v, w), u - seam, v - station, 0.0, need.down)]
    fixed = [n for n, (u, _, _) in nodes.items() if u <= seam - SLICE + ON_SURFACE]
    if not bearing:
        raise ValueError("No nodes on the knob's head")
    # The socket holds the head back against the pull: +across (u) on the head, and the shear along v.
    return EarProblem(
        nodes,
        elements,
        fixed,
        [(bearing, _direction(need, 1.0))],
        REFERENCE_LOAD,
        0.0,
        layer_axis=_layer_axis(plate),
        peak_volume=JOINT_PEAK_VOLUME,
    )


def jaw_problem(need: KnobDemand, work: Path) -> EarProblem:
    plate, station = need.high, need.station
    t = plate.thickness
    half = puzzle.PITCH / 2
    export_step(plate.body() & _box(-1, station - half, -1, SLICE, station + half, t + 1), work / "part.step")
    nodes, elements, _ = _mesh(work / "part.step", work, JOINT_MESH_SIZE)
    grow = puzzle.CLEARANCE
    bearing = [n for n, (u, v, w) in nodes.items() if _head_back((u, v, w), u, v - station, grow, need.down)]
    fixed = [n for n, (u, _, _) in nodes.items() if u >= SLICE - ON_SURFACE]
    if not bearing:
        raise ValueError("No nodes on the socket's jaws")
    return EarProblem(
        nodes,
        elements,
        fixed,
        [(bearing, _direction(need, -1.0))],
        REFERENCE_LOAD,
        0.0,
        layer_axis=_layer_axis(plate),
        peak_volume=JOINT_PEAK_VOLUME,
    )


def analyse_seam(name: str, chassis: RackChassis) -> list[JointResult]:
    need = wall_demand(chassis)
    results = []
    for joint, build in (("knob", knob_problem), ("jaws", jaw_problem)):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            problem = build(need, work)
            displacement, stresses = solve_calculix(problem, work)
            summary = _summarise(f"{name} {joint}", problem, displacement, stresses)
            results.append(JointResult(joint, summary, need.resultant_n))
    return results


def main() -> None:
    from .reference import chassis_10_inch, chassis_19_inch

    parser = argparse.ArgumentParser(description="FEA of the puzzle seam's knobs in the side walls")
    parser.add_argument("units", nargs="*", type=int, default=[1, 2, 3, 4])
    parser.add_argument("--one-piece", action="store_true", help="one-piece corners: upright teardrop knobs")
    args = parser.parse_args()
    header = f"{'design':34} {'joint':6} {'T N':>7} {'V N':>6} {'MPa@100N':>9} {'across':>7}"
    print(f"{header} {'capacity N':>11} {'factor':>7}")
    for label, build in (("chassis_10in", chassis_10_inch), ("chassis_19in", chassis_19_inch)):
        for units in args.units:
            design = f"{label}_{units}U_puzzle" + ("_1p" if args.one_piece else "")
            ears = EarStyle.HOOK if args.one_piece else EarStyle.SCREW
            chassis = build(units, ear_style=ears, one_piece=args.one_piece, toolless_box=True)
            if chassis.screwed_wall_seams:
                print(f"{design:34} side walls keep screwed splices (RackChassis.screwed_wall_seams)")
                continue
            if not chassis.left_wall.seams_u:
                print(f"{design:34} side walls print whole")
                continue
            need = wall_demand(chassis)
            for r in analyse_seam(design, chassis):
                e = r.result
                print(
                    f"{design:34} {r.joint:6} {need.tension_n:7.1f} {need.shear_n:6.1f} {e.in_layer:9.2f} "
                    f"{max(e.interlayer_shear, e.interlayer_combined):7.2f} {r.capacity_n:11.0f} {r.factor:7.1f}"
                )


if __name__ == "__main__":
    main()
