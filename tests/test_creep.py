# SPDX-License-Identifier: AGPL-3.0-or-later
"""The sustained-load fractions: provisional, but they must fall with temperature and vanish at softening."""

from pathlib import Path

import pytest

from modularack.creep import ROOM_FRACTION, CreepRow, creep_rows, long_term_fraction, read_thermal, write
from modularack.thermal import SOFTENING, Row
from modularack.thermal import write as write_thermal


@pytest.mark.parametrize("material", list(SOFTENING))
def test_the_fraction_falls_with_temperature_and_ends_at_softening(material: str) -> None:
    end = SOFTENING[material].end
    values = [long_term_fraction(material, t) for t in (20, 30, 40, end - 1, end)]
    assert values[0] == ROOM_FRACTION[material]
    assert values == sorted(values, reverse=True)
    assert values[-1] == 0.0


def test_a_design_passes_only_with_x2_left_on_its_long_term_strength() -> None:
    assert CreepRow("d", "pla", 23, 5.0, 0.4).passes
    assert not CreepRow("d", "pla", 23, 4.9, 0.4).passes


def test_a_thermal_csv_scales_into_the_creep_table_without_new_fea(tmp_path: Path) -> None:
    rows = [
        Row("d", m, t, 1.0, 9.0, 6.0, 8.0, None, 7.0 if m == "pla" else None)
        for m in SOFTENING
        for t in range(20, 125, 5)
    ]
    write_thermal(rows, tmp_path / "thermal")
    back = read_thermal(tmp_path / "thermal" / "thermal.csv")
    assert back == rows
    write(creep_rows(back), tmp_path / "creep")
    table = (tmp_path / "creep" / "creep.md").read_text()
    # PLA's worst is 6.0: x2.27 at 25 C on its long-term fraction there (0.378), x1.93 at 30 C.
    assert table.splitlines()[-1].startswith("| d | 25 |")
