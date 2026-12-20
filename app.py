"""Streamlit entry point for the grid inventory planner."""

from decimal import Decimal as D, DecimalException
from html import escape
from pathlib import Path

import streamlit as st

from calculator import FIXED, PRICE_BASED, SELL_EXAMPLE, Grid, Instrument, aligned, calculate
from views import guide, inventory, inventory_image, overview, price_map, summary

st.set_page_config(page_title="Grid inventory planner", page_icon=":material/grid_view:", layout="wide")
css = Path(__file__).with_name("styles.css").read_text(encoding="utf-8")
st.html(f"<style>{css}</style>")


def reset():
    st.session_state.clear()


def number(label, default, key, help_text=None):
    # Keep hidden side inputs across direction switches and preserve decimal precision.
    saved = "saved_" + key
    if key not in st.session_state:
        st.session_state[key] = st.session_state.get(saved, str(default))
    raw = st.text_input(label, key=key, help=help_text, max_chars=24).strip()
    st.session_state[saved] = raw
    try:
        value = D(raw)
        if value.is_finite() and -12 <= value.as_tuple().exponent and value.adjusted() <= 12:
            return value
    except DecimalException:
        pass
    errors.append(f"Enter a number for {label} with up to 12 decimal places and 13 whole digits.")
    return D(0)


def strategy(grid):
    prefix = grid.side.lower() + "_"
    a, b = st.columns(2)
    with a:
        anchor = number("Anchor", grid.anchor, prefix + "anchor")
        lower = number("Zone lower", grid.lower, prefix + "lower")
        step = number("Step (points)", grid.step, prefix + "step")
        target = number("Margin level (%)", 150, prefix + "target", "Target equity divided by used margin, in percent.")
    with b:
        liquidation = number("Liquidation", grid.liquidation, prefix + "liquidation")
        upper = number("Zone upper", grid.upper, prefix + "upper")
        lots = number("Lots per order", grid.lots, prefix + "lots")
        tp_steps = number("TP steps", grid.tp_steps, prefix + "tp_steps", "Take-profit distance in grid intervals.")
    return Grid(grid.side, anchor, lower, upper, liquidation, step, lots, target / 100, tp_steps)


def settings():
    st.html("""<div class="brand">
        <svg viewBox="0 0 36 36" aria-hidden="true">
        <rect width="36" height="36" rx="9" fill="#086858"/>
        <path d="M8 11h19M8 18h19M8 25h19" stroke="#96e3c4" stroke-width="2" stroke-linecap="round"/>
        <g fill="white"><circle cx="12" cy="11" r="3"/><circle cx="23" cy="18" r="3"/><circle cx="16" cy="25" r="3"/></g>
        </svg>Grid planner</div>""")
    a, b = st.columns(2)
    symbol = a.text_input("Symbol", "USOILc", max_chars=24, key="symbol").strip()
    currency = b.text_input("Account unit", "USC", max_chars=10, key="currency").strip()
    if not symbol or not currency:
        errors.append("Enter the symbol and account unit.")
    direction = st.radio("Direction", ["Buy", "Sell", "Both"], horizontal=True, key="direction")
    grids = []
    for default in (Grid(), SELL_EXAMPLE):
        if direction in (default.side, "Both"):
            st.html(f'<div class="section">{default.side} grid</div>')
            grids.append(strategy(default))
    st.html('<div class="section">Account settings</div>')
    with st.expander("Costs & buffer"):
        buffer = number("Capital buffer (%)", 10, "buffer")
        cost = number("Round-trip cost per lot", 0, "cost", "Account units per lot for spread, commission and swap.")
        slippage = number("Adverse exit slippage (points)", 0, "slippage")
    with st.expander("Instrument & currency"):
        contract = number("Contract size", 10, "contract", "Base units per lot")
        digits = st.number_input("Price digits", 0, 12, 3, key="digits")
        st.caption(f"Point size · {D(1).scaleb(-digits):f}")
        tick = number("Tick size", "0.001", "tick")
        minimum = number("Minimum lot", "0.01", "minimum")
        volume = number("Volume step", "0.01", "volume")
        major = st.text_input("Major currency", "USD", max_chars=10, key="major").strip()
        if not major:
            errors.append("Enter the major currency.")
        units = number("Account units per major unit", 100, "units", "Use 100 for a cent account or 1 for a standard account.")
        profit = number("Profit to major currency rate", 1, "profit")
    with st.expander("Margin settings"):
        mode = st.selectbox("Margin mode", [PRICE_BASED, FIXED], key="mode")
        if mode == PRICE_BASED:
            leverage = number("Leverage", 1000, "leverage")
            quote = number("Quote to major currency rate", 1, "quote")
            fixed = D(0)
        else:
            fixed = number("Fixed margin per lot (major)", 0, "fixed")
            leverage = quote = D(1)
        multiplier = number("Margin multiplier", 1, "multiplier")
    st.button("Reset to defaults", icon=":material/restart_alt:", on_click=reset, use_container_width=True)
    instrument = Instrument(
        contract=contract, digits=digits, tick=tick, minimum_lot=minimum, volume_step=volume,
        units=units, profit_rate=profit, mode=mode, leverage=leverage, fixed_margin=fixed,
        quote_rate=quote, multiplier=multiplier, buffer=buffer / 100, cost=cost, slippage=slippage,
    )
    return symbol, currency, major, instrument, grids


errors = []
with st.sidebar:
    symbol, currency, major, instrument, grids = settings()

results = []
if not errors:
    for grid in grids:
        try:
            results.append(calculate(instrument, grid))
        except ValueError as exc:
            errors.append(f"{grid.side} grid · {exc}")
        except DecimalException:
            errors.append(f"{grid.side} grid · Reduce the size or precision of the inputs.")

heading, export = st.columns([3.5, 1], vertical_alignment="center")
with heading:
    st.html(f'<div class="heading"><h1>Grid inventory</h1><span class="tag">{escape(symbol)}</span></div>')
if errors:
    for error in dict.fromkeys(errors):
        st.error(error)
    st.stop()

frame = inventory(results)

with export:
    st.download_button("Export PNG", inventory_image(results, instrument, symbol, currency, major),
                       "grid_inventory.png", "image/png",
                       icon=":material/download:", type="primary", disabled=frame.empty,
                       use_container_width=True, on_click="ignore")

summary(results, instrument, currency, major)
for result in results:
    if not result.orders:
        st.warning(f"No {result.grid.side.lower()} orders fall inside the zone. Check the spacing and boundaries.")
    elif any(o.tp == o.entry or not aligned(o.tp, instrument.tick) for o in result.orders):
        st.warning(f"Check {result.grid.side.lower()} TP steps. Some rounded targets are nonpositive, "
                   "equal to the entry or off the tick grid. Gross TP uses the unrounded distance.")
if any(g.side == "Sell" for g in grids):
    st.caption("Sell defaults mirror the buy example around 100. Check all sell prices for your instrument.")

planner, orders, ladder, instructions = st.tabs(["Overview", "Inventory", "Price map", "Guide"])
with planner:
    overview(results, instrument, currency)
with orders:
    st.caption(f"Active orders only · Loss and margin in {currency} at the slippage-adjusted exit")
    display = frame.astype({k: float for k in ["Entry", "Take profit", "Lots", "Loss", "Margin"]})
    st.dataframe(
        display, hide_index=True, use_container_width=True, height=min(560, 38 + len(frame) * 35),
        column_config={k: st.column_config.NumberColumn(format=f"%.{instrument.digits}f")
                       for k in ["Entry", "Take profit"]},
    )
with ladder:
    price_map(results, instrument)
with instructions:
    guide()

if instrument.cost == 0 or instrument.slippage == 0:
    omitted = " and ".join(name for name, amount in [
        ("Round-trip cost", instrument.cost), ("Exit slippage", instrument.slippage)
    ] if not amount)
    st.caption(f"{omitted} set to zero. Edit Costs & buffer to include broker estimates.")
