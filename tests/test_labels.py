# SPDX-License-Identifier: AGPL-3.0-or-later
"""Labels recessed into a face-down front: they print (their strokes bridge), cut only two layers deep, and a
real ceiling still counts as needing support."""

import pytest
from build123d import Vector

from modularack.cassette import FACE_THICKNESS, VENT_MARGIN, Blank, Vent
from modularack.labels import DEPTH, HEIGHT, Label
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


@pytest.mark.parametrize("kind", [Blank, Vent])
def test_a_module_face_carries_its_label_clear_of_the_vent(kind: type[Blank]) -> None:
    face = Plate("face", 120, 40, FACE_THICKNESS, FRAME)
    module = kind(label="NAS 1")
    module.decorate(face)
    module.add_label(face)
    labels = [f for f in face.features if isinstance(f, Label)]
    assert [f.text for f in labels] == ["NAS 1"]
    assert labels[0].u == pytest.approx(60)
    if kind is Vent:
        # In the margin under the grille, which starts at VENT_MARGIN.
        assert labels[0].v + 0.7 * HEIGHT < VENT_MARGIN
    assert not overhangs(face.body())


def test_a_label_too_long_for_the_face_is_refused() -> None:
    face = Plate("face", 60, 40, FACE_THICKNESS, FRAME)
    with pytest.raises(ValueError, match="doesn't fit"):
        Blank(label="A VERY LONG HOST NAME").add_label(face)


def test_no_label_by_default() -> None:
    face = Plate("face", 120, 40, FACE_THICKNESS, FRAME)
    Blank().add_label(face)
    assert not face.features
