"""Presentation and export helpers for the Streamlit planner."""

from decimal import Decimal as D
from html import escape
from io import BytesIO

import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

from calculator import Allocation, Instrument

try:
    import plotly.graph_objects as go
except ModuleNotFoundError:
    go = None

COLORS = {"Buy": "#09836c", "Sell": "#ce6039"}
ICONS = (
    "M3 7h16v14H3z M3 7V5l14-3v5 M15 12h6v5h-6z",
    "M3 5l7 7 4-4 7 9 M15 17h6v-6",
    "M12 2l9 4v6q-1 6-9 10-8-4-9-10V6z M8 12l3 3 5-6",
    "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
)


def amount(n: D) -> str:
    if n and abs(n) < D("0.01"):
        return f"{n:.4g}"
    return f"{n:,.2f}"


def inventory(results: list[Allocation]) -> pd.DataFrame:
    # Retain Decimal values through export. Only the UI needs floats.
    return pd.DataFrame(
        [(a.grid.side, o.level, o.entry, o.tp, o.lots, o.loss, o.margin)
         for a in results for o in a.orders],
        columns=["Side", "Level", "Entry", "Take profit", "Lots", "Loss", "Margin"],
    )


def _font(size: int, bold: bool = False):
    candidates = (
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            pass
    return ImageFont.load_default()


def inventory_image(results: list[Allocation], i: Instrument, symbol: str,
                    currency: str, major: str) -> bytes:
    """Create a compact portrait PNG of the grid summary and active inventory."""
    width = 1080
    row_height = 78
    header_height = 520
    table_header_height = 72
    footer_height = 100
    height = header_height + table_header_height + row_height * sum(len(a.orders) for a in results) + footer_height

    image = Image.new("RGB", (width, height), "#F6F8F9")
    draw = ImageDraw.Draw(image)
    title_font = _font(58, bold=True)
    symbol_font = _font(36, bold=True)
    heading_font = _font(30, bold=True)
    table_heading_font = _font(26, bold=True)
    body_font = _font(27)
    small_font = _font(23)

    draw.rounded_rectangle((48, 40, 1032, 190), radius=16, fill="#086858")
    draw.text((86, 74), "GRID INVENTORY", fill="white", font=title_font)
    draw.text((86, 145), symbol, fill="#BDE7D8", font=symbol_font)

    capital = sum(a.capital for a in results)
    loss = sum(a.loss for a in results)
    margin = sum(a.margin for a in results)
    total_lots = sum(a.total_lots for a in results)
    stats = [
        ("Required capital", f"{amount(capital)} {currency}"),
        ("Liquidation loss", f"{amount(loss)} {currency}"),
        ("Used margin", f"{amount(margin)} {currency}"),
        ("Active orders", f"{sum(len(a.orders) for a in results)}  /  {total_lots:f} lots"),
    ]
    card_width = 478
    for index, (label, value) in enumerate(stats):
        row, column = divmod(index, 2)
        left = 48 + column * 514
        top = 220 + row * 128
        right = left + card_width
        bottom = top + 108
        draw.rounded_rectangle((left, top, right, bottom), radius=12, fill="white",
                               outline="#DCE7E8", width=2)
        draw.text((left + 24, top + 18), label, fill="#586D76", font=small_font)
        draw.text((left + 24, top + 52), value, fill="#162D34", font=heading_font)

    detail_top = 478
    detail = f"1 {major} = {amount(i.units)} {currency}  |  {i.mode}"
    draw.text((48, detail_top), detail, fill="#586D76", font=small_font)

    columns = [48, 150, 270, 450, 610, 735, 900]
    headers = ["Side", "Level", "Entry", "Take profit", "Lots", "Loss", "Margin"]
    table_top = header_height
    draw.rectangle((48, table_top, 1032, table_top + table_header_height), fill="#DFEAEB")
    for left, right, label in zip(columns, columns[1:] + [1032], headers):
        draw.text((left + 12, table_top + 24), label, fill="#162D34", font=table_heading_font)

    y = table_top + table_header_height
    row_index = 0
    for allocation in results:
        for order in allocation.orders:
            alternate = "white" if row_index % 2 == 0 else "#F0F5F5"
            draw.rectangle((48, y, 1032, y + row_height), fill=alternate)
            values = (
                allocation.grid.side,
                str(order.level),
                f"{order.entry:.{i.digits}f}",
                f"{order.tp:.{i.digits}f}",
                f"{order.lots:f}",
                amount(order.loss),
                amount(order.margin),
            )
            for index, value in enumerate(values):
                draw.text((columns[index] + 12, y + 24), value, fill="#162D34", font=body_font)
            draw.line((48, y + row_height, 1032, y + row_height), fill="#DCE7E8", width=1)
            y += row_height
            row_index += 1

    draw.text((48, height - 66), "Static scenario - verify prices and broker settings",
              fill="#586D76", font=small_font)

    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def summary(results: list[Allocation], i: Instrument, currency: str, major: str):
    capital = sum(a.capital for a in results)
    stats = [
        ("Required capital", amount(capital), currency, f"{amount(capital / i.units)} {major} incl. buffer"),
        ("Liquidation loss", amount(sum(a.loss for a in results)), currency, "Including costs"),
        ("Used margin", amount(sum(a.margin for a in results)), currency, "At liquidation"),
        ("Active orders", str(sum(len(a.orders) for a in results)), "",
         f"{sum(a.total_lots for a in results):f} lots total"),
    ]
    cards = []
    for path, (label, value, unit, detail) in zip(ICONS, stats):
        cards.append(f"""<div class="stat"><div class="stat-label">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
              stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{path}"/></svg>
            {label}</div><div class="amount">{value} <small>{escape(unit)}</small></div>
            <div class="sub">{escape(detail)}</div></div>""")
    st.html('<div class="stats">' + "".join(cards) + "</div>")


def chart(results: list[Allocation], digits: int):
    if go is None:
        series = {}
        for allocation in results:
            if not allocation.orders:
                continue
            side = allocation.grid.side
            levels = [order.level for order in allocation.orders]
            series[f"{side} entry"] = pd.Series(
                [float(order.entry) for order in allocation.orders], index=levels
            )
            if len(levels) > 1:
                series[f"{side} average"] = pd.Series(
                    [float(allocation.average)] * len(levels), index=levels
                )
        if not series:
            st.info("The chart will appear when a level falls inside the zone.")
            return
        st.line_chart(pd.DataFrame(series).sort_index(), height=302)
        return

    fig = go.Figure()
    levels = set()
    for a in results:
        if not a.orders:
            continue
        side = a.grid.side
        color = COLORS[side]
        x = [o.level for o in a.orders]
        levels.update(x)
        fig.add_trace(go.Scatter(
            name=f"{side} entry", x=x, y=[float(o.entry) for o in a.orders],
            mode="lines+markers" if len(x) <= 50 else "lines",
            line=dict(color=color, width=2.6, shape="hv"),
            marker=dict(size=8, color=color, line=dict(width=1.5, color="white")),
            customdata=[[f"{o.tp:f}", f"{o.lots:f}"] for o in a.orders],
            hovertemplate=(f"{side} entry %{{y:.{digits}f}}<br>TP %{{customdata[0]}}"
                           "<br>Lots %{customdata[1]}<extra></extra>"),
        ))
        if len(x) > 1:
            avg_color = "#d08a29" if len(results) == 1 else color
            fig.add_trace(go.Scatter(
                name=f"{side} average" if len(results) > 1 else "Average entry",
                x=[x[0], x[-1]], y=[float(a.average)] * 2,
                mode="lines", line=dict(color=avg_color, dash="dash", width=1.8),
                hoverinfo="skip",
            ))
    if not levels:
        st.info("The chart will appear when a level falls inside the zone.")
        return
    fig.update_layout(
        height=302, margin=dict(t=6, b=10, l=4, r=12), hovermode="x unified",
        paper_bgcolor="white", plot_bgcolor="white", font=dict(color="#586d76", size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.04, x=0),
        xaxis=dict(title="Grid level", tickmode="array" if len(levels) <= 15 else "auto",
                   tickvals=sorted(levels) if len(levels) <= 15 else None,
                   showgrid=False, zeroline=False, automargin=True),
        yaxis=dict(gridcolor="#e6edee", zeroline=False, automargin=True),
    )
    st.plotly_chart(fig, use_container_width=True, theme=None, config={"displayModeBar": False, "scrollZoom": False})


def details(title, rows):
    body = "".join(f'<div class="pair"><span>{k}</span><b>{escape(v)}</b></div>' for k, v in rows)
    st.html(f'<div class="panel-title">{title}</div>{body}')


def overview(results, i, currency):
    left, right = st.columns([1.7, 1])
    with left, st.container(key="chart"):
        st.html('<div class="panel-head"><div class="panel-title">Entry price by level</div>'
                f'<span class="sub">Point size · {i.point:f}</span></div>')
        chart(results, i.digits)
    with right, st.container(key="breakdown"):
        if len(results) == 2:
            side = st.radio("Grid details", ["Buy", "Sell"], key="details_side", horizontal=True)
            selected = next(a for a in results if a.grid.side == side)
        else:
            selected = results[0]
        a = selected
        rows = [
            ("Orders", f"{len(a.orders)} × {a.grid.lots:f} lots"),
            ("Average entry", f"{a.average:,.{i.digits + 1}f}" if a.orders else "—"),
            ("Exit price", f"{a.exit_price:,f}"),
            ("Gross TP / order", f"{amount(a.gross_tp)} {currency}" if a.orders else "—"),
            ("TP / capital", f"{a.tp_fraction:.4%}" if a.capital else "—"),
            ("Capital buffer", f"{amount(a.reserve)} {currency}"),
            ("Required capital", f"{amount(a.capital)} {currency}"),
        ]
        details(f"{a.grid.side} grid", rows)
    if len(results) > 1:
        st.caption("Combined capital adds two independent allocations with no hedge offset.")
    st.html('<div class="panel-title">Capital breakdown</div>')
    st.dataframe(pd.DataFrame([{
        "Side": a.grid.side, "Lots": float(a.total_lots), "Loss": amount(a.loss), "Margin": amount(a.margin),
        "Target": f"{a.grid.target:.2%}", "Target equity": amount(a.margin * a.grid.target),
        "Buffer": amount(a.reserve), "Total": amount(a.capital),
    } for a in results]), hide_index=True, use_container_width=True)
    st.caption(f"Amounts in {currency} assume every order fills and remains open through the modeled exit.")


def price_map(results, i):
    st.caption("Each row is a grid level. Gaps keep their original level numbers. Prices use equal row spacing.")
    columns = st.columns(len(results))
    for col, a in zip(columns, results):
        g = a.grid
        with col:
            details(f"{g.side} boundaries", [
                ("Zone", f"{g.lower:f} – {g.upper:f}"), ("Liquidation", f"{g.liquidation:f}"),
            ])
            entries = {o.level: o.entry for o in a.orders}
            lines = [f'<div class="rung"><span>Anchor</span><i></i><b>{g.anchor:,.{i.digits}f}</b></div>']
            for level in range(1, max(entries, default=0) + 1):
                price = f"<i></i><b>{entries[level]:,.{i.digits}f}</b>" if level in entries else "—"
                lines.append(f'<div class="rung"><span>Level {level}</span>{price}</div>')
            st.html(f'<div class="ladder {g.side.lower()}">{"".join(lines)}</div>')


def guide():
    st.markdown("""
#### Configure the grid
Open the sidebar to edit the symbol, account unit and direction. Changing the symbol
only updates its label. Verify all prices, conversions and broker settings for each instrument.
The saved example is USOILc with 100 USC per USD. The original guide mentions a separate gold example.

Each side starts one step from its anchor. Buy entries descend and sell entries rise.
Only entries inside the inclusive zone are active. The limit is 500 levels from the anchor.
One point is 10 raised to the negative price digits. Verify the tick and volume step separately.

#### Read the results
- **Liquidation** is your scenario boundary. Slippage lowers the buy exit and raises the sell exit.
- **Loss** uses the adverse price difference × lots × contract size × profit conversion × account units,
  plus round-trip cost per lot × lots. Include commission, spread and swap in the cost estimate.
- **Price-based margin** uses contract size × adjusted exit × quote conversion ÷ leverage.
  **Fixed per lot** uses the broker's amount in major currency. Both values are multiplied
  by lots, account units and the margin multiplier.
- **Required capital** equals (loss + margin × target margin level) × (1 + buffer).
  Enter 150 for a 150% margin level. Each side funds its own exposure.
- **Gross TP** is the value of the configured take-profit distance before costs.
  The percentage divides one order's gross TP by that side's required capital.

The calculation assumes linear price exposure, constant conversion rates, all entries filled
and no early closes. It excludes tiered margin, hedge offsets and automatic broker stop-out rules.
No live quotes or orders are involved.

[MT5 profit reference](https://www.mql5.com/en/docs/trading/ordercalcprofit)
· [MT5 margin reference](https://www.mql5.com/en/docs/trading/ordercalcmargin)
""")
