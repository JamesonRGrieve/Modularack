# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sustained load: every strength check again with the material's long-term (creep-rupture) strength.

A rack carries its chassis for years, so the weight is a sustained load, and a polymer under sustained
stress keeps straining and can break well below its short-term strength. `thermal` gives short-term factors
for each material at each ambient temperature; this scales each by the fraction of short-term strength the
material keeps under a load held for years at that temperature, `long_term_fraction`.

**The fractions are provisional.** No published creep-rupture curve for FFF-printed PLA, PETG, ABS, ASA, PC
or nylon could be found (2026-12-04). The anchors used:

- PETG printed solid (Polymers 2025, 17, 2075, PMC12349189, 21 C, 5 and 20 h holds): below 50% of strength
  creep stayed small and bounded; at 70% it grew to a quarter of the elastic strain in 5 h. So 0.5 at room
  temperature is taken for the amorphous, glassy materials (PETG, ABS, ASA, PC).
- PLA creeps more near its glass transition, which a warm rack approaches; 0.4 at room temperature. Annealed
  PLA (90 C, 2 h) resists creep better (Eur. J. Mech. A 2025), which this ignores.
- Nylon softens with moisture and is already near its E' onset at room temperature; 0.35.

Toward the softening end each fraction falls to nothing, as creep speeds up approaching Tg, on top of the
short-term retention `thermal` already applies. Creep coupons (a printed bar under a hanging weight in a
warm box, `coupons`) are what should replace these numbers.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path

from .chassis import RackChassis
from .fea import SAFETY_FACTOR
from .thermal import REFERENCE_TEMPERATURE, SOFTENING, Row

ROOM_FRACTION: dict[str, float] = {"pla": 0.40, "petg": 0.50, "abs": 0.50, "asa": 0.50, "pc": 0.50, "pa": 0.35}
"""Long-term strength over short-term at room temperature: see the module docstring."""
OUTPUT_DIR = Path("build/creep")


def long_term_fraction(material: str, temperature: float) -> float:
    """The fraction of short-term strength a load held for years may use, at `temperature`."""
    room = ROOM_FRACTION[material]
    end = SOFTENING[material].end
    if temperature <= REFERENCE_TEMPERATURE:
        return room
    if temperature >= end:
        return 0.0
    return room * (end - temperature) / (end - REFERENCE_TEMPERATURE)


@dataclass(frozen=True)
class CreepRow:
    design: str
    material: str
    temperature: int
    short_term: float
    """The weakest short-term factor (`thermal.Row.worst`)."""
    fraction: float

    @property
    def sustained(self) -> float:
        return self.short_term * self.fraction

    @property
    def passes(self) -> bool:
        return self.sustained >= SAFETY_FACTOR


def creep_rows(thermal_rows: list[Row]) -> list[CreepRow]:
    return [
        CreepRow(r.design, r.material, r.temperature, r.worst, long_term_fraction(r.material, r.temperature))
        for r in thermal_rows
    ]


def sustained_limit(rows: list[CreepRow], design: str, material: str) -> int | None:
    """The highest 5 degree step at which the design holds x2 on its long-term strength in `material`."""
    ok = [r.temperature for r in rows if r.design == design and r.material == material and r.passes]
    return max(ok) if ok else None


def write(rows: list[CreepRow], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    designs = sorted({r.design for r in rows})
    lines = [
        "# Sustained load (provisional creep fractions, see `creep`)",
        "",
        "The highest ambient (C) at which each design holds x2 on its long-term strength; - is never.",
        "",
        "| design | " + " | ".join(SOFTENING) + " |",
        "|---|" + "---|" * len(SOFTENING),
    ]
    for design in designs:
        cells = []
        for material in SOFTENING:
            limit = sustained_limit(rows, design, material)
            cells.append("-" if limit is None else str(limit))
        lines.append(f"| {design} | " + " | ".join(cells) + " |")
    (output / "creep.md").write_text("\n".join(lines) + "\n")


def read_thermal(path: Path, names: set[str] | None = None) -> list[Row]:
    """The rows of a `thermal.csv`, optionally only these designs."""

    def number(text: str) -> float | None:
        return float(text) if text else None

    found = []
    with path.open(newline="") as handle:
        for line in csv.DictReader(handle):
            if names and line["design"] not in names:
                continue
            found.append(
                Row(
                    line["design"],
                    line["material"],
                    int(line["temperature"]),
                    float(line["retention"]),
                    float(line["ear_in_layer"]),
                    float(line["ear_across_layers"]),
                    float(line["wall"]),
                    number(line["strut"]),
                    number(line["joints"]),
                )
            )
    return found


def main() -> None:
    from .reference import reference_builders
    from .thermal import basis, rows

    parser = argparse.ArgumentParser(description="Strength checks under sustained load (creep)")
    parser.add_argument("names", nargs="*")
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR)
    parser.add_argument(
        "--thermal", type=Path, help="a thermal.csv already written by `thermal`: scale its rows, no new FEA"
    )
    args = parser.parse_args()
    if args.thermal is not None:
        write(creep_rows(read_thermal(args.thermal, set(args.names))), args.output)
        return
    builders = reference_builders()
    names = args.names or [n for n in builders if n.startswith("chassis_")]
    found: list[CreepRow] = []
    for name in names:
        chassis = builders[name]()
        assert isinstance(chassis, RackChassis)
        found += creep_rows(rows(name, chassis, basis(name, chassis)))
    write(found, args.output)


if __name__ == "__main__":
    main()
