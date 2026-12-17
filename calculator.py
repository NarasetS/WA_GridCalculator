"""Grid inventory calculations in account units, independent of Streamlit."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal as D
from typing import Literal

MAX_LEVELS = 500
PRICE_BASED = "Price-based"
FIXED = "Fixed per lot"
Side = Literal["Buy", "Sell"]


@dataclass(frozen=True)
class Instrument:
    contract: D = D(10)
    digits: int = 3
    tick: D = D("0.001")
    minimum_lot: D = D("0.01")
    volume_step: D = D("0.01")
    units: D = D(100)
    profit_rate: D = D(1)
    mode: str = PRICE_BASED
    leverage: D = D(1000)
    fixed_margin: D = D(0)
    quote_rate: D = D(1)
    multiplier: D = D(1)
    buffer: D = D("0.1")
    cost: D = D(0)
    slippage: D = D(0)

    @property
    def point(self) -> D:
        return D(1).scaleb(-self.digits)


@dataclass(frozen=True)
class Grid:
    side: Side = "Buy"
    anchor: D = D(100)
    lower: D = D(90)
    upper: D = D(100)
    liquidation: D = D(20)
    step: D = D(1000)  # points
    lots: D = D("0.1")
    target: D = D("1.5")
    tp_steps: D = D(1)


# The workbook only supplies buy inputs. Reflect its prices for a sell example.
SELL_EXAMPLE = Grid(side="Sell", lower=D(100), upper=D(110), liquidation=D(180))


@dataclass(frozen=True)
class Order:
    level: int
    entry: D
    tp: D
    lots: D
    loss: D
    margin: D


@dataclass(frozen=True)
class Allocation:
    grid: Grid
    orders: tuple[Order, ...]
    exit_price: D
    total_lots: D
    average: D | None
    gross_tp: D
    loss: D
    margin: D
    reserve: D
    capital: D

    @property
    def tp_fraction(self) -> D | None:
        return self.gross_tp / self.capital if self.capital else None


def aligned(value: D, increment: D) -> bool:
    ratio = value / increment
    nearest = ratio.to_integral_value()
    return nearest > 0 and abs(ratio - nearest) < D("0.000001")


def validate(i: Instrument, g: Grid) -> None:
    """Planner B31/C31 checks with actionable error messages."""
    if not 0 <= i.digits <= 12:
        raise ValueError("Use 0 to 12 price digits.")
    if min(i.contract, i.tick, i.minimum_lot, i.volume_step) <= 0:
        raise ValueError("Contract size, tick size, minimum lot and volume step must be positive.")
    if min(i.units, i.profit_rate, i.quote_rate, i.leverage, i.multiplier) <= 0:
        raise ValueError("Account units, conversion rates, leverage and margin multiplier must be positive.")
    if i.mode not in (PRICE_BASED, FIXED):
        raise ValueError("Choose price-based or fixed margin.")
    if i.mode == FIXED and i.fixed_margin <= 0:
        raise ValueError("Enter a positive fixed margin per lot in major currency.")
    if min(i.buffer, i.cost, i.slippage) < 0:
        raise ValueError("Buffer, costs and slippage cannot be negative.")
    if min(g.anchor, g.lower, g.liquidation, g.step, g.target, g.tp_steps) <= 0:
        raise ValueError("Prices, grid step, target margin and TP steps must be positive.")
    if g.upper < g.lower:
        raise ValueError("Zone upper must be at least zone lower.")
    if g.lots < i.minimum_lot or not aligned(g.lots, i.volume_step):
        raise ValueError(f"Lots must be at least {i.minimum_lot} and a multiple of {i.volume_step}.")
    distance = g.step * i.point
    if not aligned(distance, i.tick) or not aligned(g.anchor, i.tick):
        raise ValueError("Anchor and grid spacing must be multiples of the tick size.")
    if distance % i.point or g.anchor % i.point:
        raise ValueError("Increase price digits or use whole points for the anchor and spacing.")
    if g.side == "Buy":
        if g.anchor < g.upper or g.liquidation >= g.lower:
            raise ValueError("Set the buy anchor at or above the zone and liquidation below it.")
        if g.liquidation <= i.slippage * i.point:
            raise ValueError("Buy slippage would make the exit price zero or negative.")
        span = g.anchor - g.lower
    elif g.side == "Sell":
        if g.anchor > g.lower or g.liquidation <= g.upper:
            raise ValueError("Set the sell anchor at or below the zone and liquidation above it.")
        span = g.upper - g.anchor
    else:
        raise ValueError("Choose Buy or Sell.")
    if span >= (MAX_LEVELS + 1) * distance:
        raise ValueError(f"Increase grid spacing or narrow the zone to fit {MAX_LEVELS} levels from the anchor.")


def calculate(i: Instrument, g: Grid) -> Allocation:
    validate(i, g)
    direction = -1 if g.side == "Buy" else 1
    spacing = g.step * i.point
    exit_price = g.liquidation + direction * i.slippage * i.point
    margin_per_lot = (i.fixed_margin if i.mode == FIXED else
                      i.contract * exit_price * i.quote_rate / i.leverage)
    margin = g.lots * i.units * i.multiplier * margin_per_lot
    value_per_price_unit = g.lots * i.contract * i.profit_rate * i.units

    orders = []
    for level in range(1, MAX_LEVELS + 1):
        entry = (g.anchor + direction * level * spacing).quantize(i.point, ROUND_HALF_UP)
        if not g.lower <= entry <= g.upper:
            continue
        tp = (entry - direction * spacing * g.tp_steps).quantize(i.point, ROUND_HALF_UP)
        loss = direction * (exit_price - entry) * value_per_price_unit + g.lots * i.cost
        orders.append(Order(level, entry, tp, g.lots, loss, margin))

    total_lots = g.lots * len(orders)
    average = sum(o.entry * o.lots for o in orders) / total_lots if orders else None
    gross_tp = spacing * g.tp_steps * value_per_price_unit
    total_loss = sum((o.loss for o in orders), D(0))
    total_margin = margin * len(orders)
    base = total_loss + total_margin * g.target
    return Allocation(g, tuple(orders), exit_price, total_lots, average, gross_tp,
                      total_loss, total_margin, base * i.buffer, base * (1 + i.buffer))
