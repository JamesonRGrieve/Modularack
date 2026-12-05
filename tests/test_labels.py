# SPDX-License-Identifier: AGPL-3.0-or-later
"""Labels recessed into a face-down front: they print (their strokes bridge), cut only two layers deep, and a
real ceiling still counts as needing support."""

from build123d import Vector

from modularack.labels import DEPTH, Label
from modularack.plate import Frame, Plate
from modularack.printability import overhangs

FRAME = Frame(Vector(0, 0, 0), Vector(1, 0, 0), Vector(0, 0, 1))


def test_a_label_prints_and_stays_two_layers_deep() -> None:
    plate = Plate("face", 80, 30, 3, FRAME)
    whole = plate.body().volume
    plate.add(Label("BAY 3", 40, 15))
    body = plate.body()
    assert body.volume < whole
    assert not overhangs(body)
    removed = Plate("ref", 80, 30, 3, FRAME).body() - body
    assert removed.bounding_box().max.Z <= DEPTH + 1e-6
