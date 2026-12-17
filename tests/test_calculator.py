from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from calculator import FIXED, SELL_EXAMPLE, Grid, Instrument, calculate


def test_default_matches_planner_and_inventory():
    a = calculate(Instrument(), Grid())
    assert len(a.orders) == 10
    assert a.total_lots == 1
    assert a.average == D("94.5")
    assert a.gross_tp == 100
    assert a.loss == 74500
    assert a.margin == 20
    assert a.capital == 81983
    assert a.tp_fraction == D(100) / 81983
    assert a.capital / 100 == D("819.83")
    for n, o in enumerate(a.orders, 1):
        assert (o.level, o.entry, o.tp, o.lots, o.loss, o.margin) == (
            n, 100 - n, 101 - n, D("0.1"), 8000 - n * 100, 2
        )


def test_saved_workbook_values_when_available():
    source = Path(__file__).resolve().parents[1] / "Universal_Grid_Inventory_V3_Oil.xlsm"
    if not source.exists():
        pytest.skip("Optional workbook is kept outside source control")

    def cells(archive, sheet):
        xml = ElementTree.fromstring(archive.read(f"xl/worksheets/sheet{sheet}.xml"))
        return {c.get("r"): c.findtext("{*}v") for c in xml.findall(".//{*}c")}

    with ZipFile(source) as archive:
        planner, inventory = cells(archive, 1), cells(archive, 2)
    a = calculate(Instrument(), Grid())
    actual = [len(a.orders), a.total_lots, a.average, a.gross_tp, a.tp_fraction, a.loss, a.margin, a.capital]
    for row, value in enumerate(actual, 33):
        assert abs(value - D(planner[f"B{row}"])) < D("1e-12")
    for row, o in enumerate(a.orders, 5):
        for col, value in zip("ABCDEF", (o.level, o.entry, o.tp, o.lots, o.loss, o.margin)):
            assert D(inventory[f"{col}{row}"]) == value


def test_sell_mirrors_entry_and_exit_direction():
    a = calculate(Instrument(), SELL_EXAMPLE)
    assert (a.orders[0].entry, a.orders[0].tp, a.orders[-1].entry) == (101, 100, 110)
    assert a.average == D("105.5")
    assert (a.loss, a.margin, a.capital) == (74500, 180, 82247)


@pytest.mark.parametrize("grid,exit_price", [(Grid(), "19.5"), (SELL_EXAMPLE, "180.5")])
def test_conversions_slippage_and_round_trip_cost(grid, exit_price):
    i = Instrument(slippage=D(500), cost=D(3), profit_rate=D(2), quote_rate=D(3),
                   multiplier=D(2), units=D(10))
    a = calculate(i, grid)
    assert a.exit_price == D(exit_price)
    assert a.loss == 15003  # 75 average adverse move × 10 contract × 2 × 10 units + 3
    assert a.gross_tp == 20
    assert a.margin == D(exit_price) * D("0.6")
    assert a.capital == (a.loss + a.margin * grid.target) * D("1.1")


def test_fixed_margin_in_major_units():
    i = Instrument(mode=FIXED, fixed_margin=D(4), multiplier=D("1.2"), quote_rate=D(9))
    for g in (Grid(), SELL_EXAMPLE):
        assert calculate(i, g).margin == 480


def test_inclusive_zone_does_not_renumber_levels():
    a = calculate(Instrument(), Grid(lower=D(96), upper=D(98)))
    assert [o.level for o in a.orders] == [2, 3, 4]
    assert a.average == 97


def test_empty_zone_has_no_division_by_zero():
    a = calculate(Instrument(), Grid(lower=D("99.1")))
    assert a.capital == 0 and not a.orders
    assert a.tp_fraction is a.average is None


def test_round_half_up_and_derived_point():
    i = Instrument(digits=2, tick=D("0.01"))
    a = calculate(i, Grid(step=D(5), lower=D("99.9"), tp_steps=D("0.5")))
    assert a.orders[0].tp == D("99.98")
    assert a.gross_tp == D("2.5")


@pytest.mark.parametrize("grid", [Grid(), SELL_EXAMPLE])
def test_500_levels_from_anchor(grid):
    a = calculate(Instrument(), replace(grid, step=D(20)))
    assert len(a.orders) == 500
    with pytest.raises(ValueError, match="500 levels"):
        calculate(Instrument(), replace(grid, step=D(19)))


@pytest.mark.parametrize("inst,grid,message", [
    (Instrument(volume_step=D("0.03")), Grid(), "multiple"),
    (Instrument(tick=D("0.3")), Grid(), "tick size"),
    (Instrument(tick=D("0.0005")), Grid(step=D("0.5")), "whole points"),
    (Instrument(slippage=D(20000)), Grid(), "slippage"),
    (Instrument(cost=D(-1)), Grid(), "negative"),
    (Instrument(leverage=D(0)), Grid(), "positive"),
    (Instrument(mode=FIXED), Grid(), "fixed margin"),
    (Instrument(), Grid(step=D(0)), "positive"),
    (Instrument(), Grid(liquidation=D(90)), "buy anchor"),
    (Instrument(), replace(SELL_EXAMPLE, liquidation=D(110)), "sell anchor"),
])
def test_reject_invalid_parameters(inst, grid, message):
    with pytest.raises(ValueError, match=message):
        calculate(inst, grid)
