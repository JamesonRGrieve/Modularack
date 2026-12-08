# SPDX-License-Identifier: AGPL-3.0-or-later
"""FEA of the server rails' and shelf beams' jigsaw joints (needs gmsh and CalculiX, like test_fea)."""

import pytest

from modularack.fea import SAFETY_FACTOR
from modularack.rail_fea import analyse_seam, rail_demand, shelf_demand
from modularack.servers import Sacrifice


def test_the_lowest_knob_carries_the_most_tension() -> None:
    need = rail_demand(Sacrifice.UNIT)
    assert need.tension_n > need.shear_n > 0
    assert need.below < need.above


@pytest.mark.parametrize("seam", ["unit", "hole", "shelf"])
def test_the_jigsaw_knob_and_jaws_hold_at_x2(seam: str) -> None:
    need = shelf_demand() if seam == "shelf" else rail_demand(Sacrifice(seam))
    for result in analyse_seam(need):
        assert result.factor >= SAFETY_FACTOR, (result.part, result.result)
