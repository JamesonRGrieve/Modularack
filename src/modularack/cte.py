# SPDX-License-Identifier: AGPL-3.0-or-later
"""A printed chassis in a rack of another material: the thermal expansion mismatch across the posts.

A chassis is fitted at room temperature (`thermal.REFERENCE_TEMPERATURE`). Warmer, its plastic grows more than
a steel or aluminium rack (or a rack printed in another filament), so its ears try to move apart by

    growth = (alpha_chassis - alpha_rack) * hole_spacing * (T - fitted)

across the two posts. What takes it up:

- **play:** a square-hole ear's hooks and pegs are narrower than the 9.525 mm hole, and the chassis can slide
  sideways in it. The total play across both posts is the hole less the widest mount, less what a rack at the
  edge of its hole-spacing spread has already used. Screwed ears are taken as having none: a torqued screw
  holds by friction, and on a rack at the edge of tolerance the screw already sits at its slot's end.
- **the chassis:** past the play, the floor and cover (each a plate spanning the width) are squeezed by the
  rest as a strain, `constrained_strain`, at a stress of E times that strain. E follows the same retention
  with temperature as the strength (`thermal.retention`).

Rows stop where the chassis's filament, or a printed rack's, has no strength left (`thermal.retention`).

The rack is taken as rigid and the screws as never slipping, so past the play this is an upper bound. Two
checks: the squeeze against the in-layer strength (x2 to pass), and against the strain at which the floor
buckles as a plate simply supported on all four edges (`buckling_strain`): its loaded edges are the depth,
and the modules sitting on it and the walls holding its edges are ignored, so that's a floor too.
"""

from __future__ import annotations

import argparse
import csv
import logging
import math
from dataclasses import asdict, dataclass
from pathlib import Path

from .chassis import FLOOR_THICKNESS, EarStyle, RackChassis
from .fea import SAFETY_FACTOR
from .hooks import SQUARE_HOLE, RackHook, RackPeg, SpringHook
from .plate import Plate
from .thermal import REFERENCE_TEMPERATURE, SOFTENING, TEMPERATURES, retention

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("build/cte")

EXPANSION: dict[str, tuple[float, str]] = {
    "pla": (79.0e-6, "printed PLA, 79.0 +/- 16.2 um/m.K (FBG-measured, Materials 2024, PMC11433601)"),
    "petg": (79.8e-6, "printed PETG, 79.8 +/- 2.1 um/m.K (FBG-measured, Materials 2024, PMC11433601)"),
    "abs": (96.0e-6, "printed ABS, 96.0 +/- 6.9 um/m.K (FBG-measured, Materials 2024, PMC11433601)"),
    "asa": (98.0e-6, "ASA, 98 um/m.K (Simplify3D material properties table; handbook, not measured printed)"),
    "pc": (69.0e-6, "PC, 69 um/m.K (Simplify3D material properties table; handbook, not measured printed)"),
    "pa": (95.0e-6, "nylon, 95 um/m.K (Simplify3D material properties table; handbook, not measured printed)"),
}
"""Linear thermal expansion of each filament, 1/K. No filament's data sheet gives one (Prusament PLA, PETG,
ASA, PC Blend; Polymaker PolyLite ABS V5.6, PolyMide CoPA V5.5)."""
RACKS: dict[str, tuple[float, str]] = {
    "steel": (12.0e-6, "carbon steel, 12 um/m.K (typical handbook value, 11-13)"),
    "aluminium": (23.4e-6, "aluminium 6063, 23.4 um/m.K (typical handbook value)"),
    **{f"printed-{k}": v for k, v in EXPANSION.items()},
}
"""The rack's posts: bought steel or aluminium, or a printed rack in any filament."""


@dataclass(frozen=True)
class Row:
    design: str
    rack: str
    material: str
    temperature: int
    growth_mm: float
    """How far the ears try to move apart (negative: together), across both posts."""
    play_mm: float
    constrained_strain: float
    stress_mpa: float
    strength_factor: float
    buckling_strain: float

    @property
    def buckles(self) -> bool:
        return self.constrained_strain > self.buckling_strain

    @property
    def passes(self) -> bool:
        return self.strength_factor >= SAFETY_FACTOR and not self.buckles


def mount_play(chassis: RackChassis) -> float:
    """Sideways play across both posts, mm: the hole less the widest hook or peg, less the rack's spread in
    hole spacing (a rack at the narrow end of it uses that much up). `hooks.hook_width` leaves the running
    clearance, so this is twice `HOOK_SIDE_CLEARANCE` on a hook ear."""
    if chassis.ear_style is EarStyle.SCREW:
        return 0.0
    ear = chassis.children[f"{chassis.name}_left_ear"]
    assert isinstance(ear, Plate)
    widths = [f.band[1] - f.band[0] for f in ear.features if isinstance(f, RackHook | RackPeg | SpringHook)]
    if not widths:
        raise ValueError(f"{chassis.name}: no hooks or pegs on a square-hole ear")
    return max(0.0, SQUARE_HOLE - max(widths) - chassis.rack.hole_spacing_tolerance)


def buckling_strain(chassis: RackChassis, poisson: float) -> float:
    """The strain across the width at which the floor buckles: a plate, simply supported on four edges."""
    a, b = chassis.floor_width, chassis.depth
    k = min((m * b / a + a / (m * b)) ** 2 for m in range(1, 6))
    return k * math.pi**2 / (12 * (1 - poisson**2)) * (FLOOR_THICKNESS / b) ** 2


def rows(name: str, chassis: RackChassis) -> list[Row]:
    play = mount_play(chassis)
    span = chassis.rack.hole_spacing
    out: list[Row] = []
    for rack, (alpha_rack, _) in RACKS.items():
        for key, softening in SOFTENING.items():
            m = softening.material
            alpha = EXPANSION[key][0]
            buckling = buckling_strain(chassis, m.poisson)
            rack_softening = SOFTENING.get(rack.removeprefix("printed-"))
            for temperature in TEMPERATURES:
                r = retention(softening, temperature)
                if r == 0 or (rack_softening is not None and retention(rack_softening, temperature) == 0):
                    break  # the chassis or a printed rack has softened away: nothing left to check
                growth = (alpha - alpha_rack) * span * (temperature - REFERENCE_TEMPERATURE)
                strain = max(0.0, abs(growth) - play) / span
                stress = m.modulus * r * strain
                factor = math.inf if stress == 0 else m.in_layer_strength * r / stress
                out.append(Row(name, rack, key, temperature, growth, play, strain, stress, factor, buckling))
    return out


def first_failure(design_rows: list[Row], rack: str, material: str) -> int | None:
    """The lowest temperature step at which the mismatch fails (buckles the floor or falls under x2)."""
    bad = [r.temperature for r in design_rows if r.rack == rack and r.material == material and not r.passes]
    return min(bad) if bad else None


def write(all_rows: list[Row], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    with (output / "cte.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*asdict(all_rows[0]), "buckles", "passes"])
        writer.writeheader()
        for r in all_rows:
            writer.writerow({**asdict(r), "buckles": r.buckles, "passes": r.passes})
    lines = [
        "# Expansion mismatch against the rack",
        "",
        f"The lowest ambient temperature (5 degree steps from {TEMPERATURES[0]} C, fitted at "
        f"{REFERENCE_TEMPERATURE:g} C) at which the chassis, held at its posts with no slip past its play,",
        "buckles its floor or falls under x2 in compression. A dash: it holds until the chassis's filament, or a",
        "printed rack's, has softened away (`thermal.md` covers that). Upper bound: see `modularack.cte`.",
        "",
    ]
    for design in sorted({r.design for r in all_rows}):
        sub = [r for r in all_rows if r.design == design]
        lines += [
            f"## {design}",
            "",
            f"Play across both posts {sub[0].play_mm:.2f} mm.",
            "",
            "| rack | " + " | ".join(SOFTENING) + " |",
            "|---|" + "---|" * len(SOFTENING),
        ]
        for rack in RACKS:
            cells = [first_failure(sub, rack, k) for k in SOFTENING]
            lines.append(f"| {rack} | " + " | ".join(f"{c} C" if c is not None else "-" for c in cells) + " |")
        lines.append("")
    lines += ["## Sources", ""]
    lines += [f"- {k}: {s}" for k, (_, s) in EXPANSION.items()]
    lines += [f"- {k}: {s}" for k, (_, s) in RACKS.items() if not k.startswith("printed-")]
    (output / "cte.md").write_text("\n".join(lines) + "\n")


def main() -> None:
    from .reference import reference_builders

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Thermal expansion mismatch of the reference chassis.")
    parser.add_argument("names", nargs="*", help="reference designs (default: every chassis)")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    builders = reference_builders()
    names = args.names or [n for n in builders if n.startswith("chassis_")]
    all_rows: list[Row] = []
    for name in names:
        chassis = builders[name]()
        assert isinstance(chassis, RackChassis)
        design_rows = rows(name, chassis)
        all_rows += design_rows
        logger.info(
            "%s: play %.2f mm; steel rack fails at %s",
            name,
            design_rows[0].play_mm,
            ", ".join(f"{k} {first_failure(design_rows, 'steel', k)}" for k in SOFTENING),
        )
    write(all_rows, args.output)


if __name__ == "__main__":
    main()
