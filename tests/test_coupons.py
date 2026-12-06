# SPDX-License-Identifier: AGPL-3.0-or-later
"""Coupons: small prints of every critical fit, cut from the real parts."""

import pytest
from build123d import Box, Pos, Vector

from modularack.checks import check
from modularack.coupons import (
    COUPON_NOTES,
    CREEP_GAUGE,
    CREEP_HOLE_FROM_END,
    CREEP_NOTES,
    CREEP_THICKNESS,
    Coupon,
    CouponSet,
    SledCoupon,
    creep_bar,
)
from modularack.plate import Plate
from modularack.print_settings import SOLID


@pytest.fixture(scope="module")
def coupons() -> CouponSet:
    return CouponSet()


def test_every_coupon_prints_alone_and_the_pairs_mate(coupons: CouponSet) -> None:
    report = check(coupons)
    assert report.clean, report


def test_every_fit_has_its_coupon_and_its_instructions(coupons: CouponSet) -> None:
    names = {
        c.name.removesuffix("_a").removesuffix("_b")
        for c in coupons.children.values()
        if isinstance(c, Coupon | SledCoupon)
    }
    assert names == set(COUPON_NOTES)


def test_the_edge_insert_coupon_lists_its_hardware(coupons: CouponSet) -> None:
    assert sum("insert" in item.lower() for item in coupons.hardware) == 2
    assert sum("countersunk" in item for item in coupons.hardware) == 2


def _section(bar: Plate, u: float) -> float:
    """The bar's cross-section area at u, from a 0.1 mm slab."""
    slab = Pos(u, bar.width / 2, bar.thickness / 2) * Box(0.1, bar.width + 2, bar.thickness + 2)
    return (bar.body() & slab).volume / 0.1


@pytest.mark.parametrize("upright", [False, True])
def test_a_creep_bar_breaks_in_its_gauge_not_at_a_pin_hole(upright: bool) -> None:
    bar = creep_bar("creep", upright, 0.0)
    gauge = _section(bar, bar.length / 2)
    hole = _section(bar, CREEP_HOLE_FROM_END)
    assert gauge == pytest.approx(CREEP_GAUGE * CREEP_THICKNESS, rel=0.01)
    # A pin-loaded hole peaks at about 2.3 times its net-section stress.
    assert hole > 2.3 * gauge


def test_the_creep_bars_print_solid_one_flat_and_one_upright(coupons: CouponSet) -> None:
    bars = [coupons.children[name] for name in CREEP_NOTES]
    assert all(isinstance(b, Plate) and b.print_settings is SOLID for b in bars)
    assert [b.print_up for b in bars if isinstance(b, Plate)] == [None, Vector(1, 0, 0)]
