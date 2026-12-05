# SPDX-License-Identifier: AGPL-3.0-or-later
"""Patterned grilles: they print without supports, build the same every time, and open at least as much
area as the plain slots they replace."""

import pytest
from build123d import Vector

from modularack.cassette import VENT_SLOT_PITCH, VENT_SLOT_WIDTH
from modularack.grille import Grille, GrillePattern, open_fraction
from modularack.plate import Frame, Plate
from modularack.printability import overhangs

FRAME = Frame(Vector(0, 0, 0), Vector(1, 0, 0), Vector(0, 0, 1))


def _plate(pattern: GrillePattern) -> tuple[Plate, Grille]:
    plate = Plate("face", 120, 40, 3, FRAME)
    grille = Grille(10, 8, 110, 32, pattern)
    plate.add(grille)
    return plate, grille


@pytest.mark.parametrize("pattern", [GrillePattern.HEX, GrillePattern.VORONOI])
def test_a_grille_prints_without_supports(pattern: GrillePattern) -> None:
    plate, _ = _plate(pattern)
    assert not overhangs(plate.body())


@pytest.mark.parametrize("pattern", [GrillePattern.HEX, GrillePattern.VORONOI])
def test_a_grille_opens_more_than_the_slots(pattern: GrillePattern) -> None:
    plate, grille = _plate(pattern)
    assert open_fraction(plate, grille) > VENT_SLOT_WIDTH / VENT_SLOT_PITCH


def test_voronoi_cells_are_the_same_every_build() -> None:
    first = _plate(GrillePattern.VORONOI)[0].body().volume
    second = _plate(GrillePattern.VORONOI)[0].body().volume
    assert first == pytest.approx(second)


def test_grilles_refuse_an_upright_plate() -> None:
    plate, _ = _plate(GrillePattern.HEX)
    plate.set_print_up(Vector(0, 1, 0))
    with pytest.raises(ValueError, match="printed flat"):
        plate.body()
