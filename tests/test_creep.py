# SPDX-License-Identifier: AGPL-3.0-or-later
"""The sustained-load fractions: provisional, but they must fall with temperature and vanish at softening."""

import pytest

from modularack.creep import ROOM_FRACTION, CreepRow, long_term_fraction
from modularack.thermal import SOFTENING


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
