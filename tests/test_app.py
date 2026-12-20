from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from calculator import Grid, Instrument, calculate
from views import inventory, inventory_image


@pytest.fixture
def app():
    path = Path(__file__).resolve().parents[1] / "app.py"
    instance = AppTest.from_file(str(path), default_timeout=20).run()
    assert not instance.exception and not instance.error
    return instance


def html(app):
    return "".join(element.proto.body for element in app.get("html"))


def test_initial_view_and_combined_totals(app):
    assert [tab.label for tab in app.tabs] == ["Overview", "Inventory", "Price map", "Guide"]
    assert "81,983.00" in html(app) and "819.83 USD" in html(app)
    assert len(app.dataframe[1].value) == 10
    app.radio(key="direction").set_value("Both").run()
    assert not app.exception
    assert "164,230.00" in html(app)
    assert len(app.dataframe[1].value) == 20
    app.radio(key="details_side").set_value("Sell").run()
    assert "82,247.00 USC" in html(app)


def test_app_uses_native_chart_without_plotly(monkeypatch):
    import views

    rendered = []
    monkeypatch.setattr(views, "go", None)
    monkeypatch.setattr(st, "line_chart", lambda *args, **kwargs: rendered.append(args))
    path = Path(__file__).resolve().parents[1] / "app.py"
    instance = AppTest.from_file(str(path), default_timeout=20).run()

    assert not instance.exception
    assert rendered


def test_unusable_tp_and_zero_cost_disclosures(app):
    assert any("set to zero" in c.value for c in app.caption)
    app.text_input(key="buy_tp_steps").set_value("0.0001").run()
    assert any("rounded targets" in w.value for w in app.warning)


def test_input_changes_and_reset(app):
    app.text_input(key="cost").set_value("100").run()
    assert "82,093.00" in html(app)
    app.radio(key="direction").set_value("Sell").run()
    app.text_input(key="sell_lots").set_value("0.2").run()
    assert "164,714.00" in html(app)
    app.radio(key="direction").set_value("Buy").run()
    app.radio(key="direction").set_value("Sell").run()
    assert app.text_input(key="sell_lots").value == "0.2"
    app.button[0].click().run()
    assert not app.exception
    assert "81,983.00" in html(app) and app.radio[0].value == "Buy"


def test_invalid_inputs_suppress_stale_results(app):
    app.text_input(key="buy_step").set_value("NaN").run()
    assert app.error and not app.dataframe and not app.exception
    app.text_input(key="buy_step").set_value("1000").run()
    app.selectbox(key="mode").select("Fixed per lot").run()
    assert app.error and not app.dataframe
    app.text_input(key="fixed").set_value("2").run()
    assert not app.error and "82,280.00" in html(app)


def test_empty_and_large_grids(app):
    app.text_input(key="buy_step").set_value("11000").run()
    assert app.warning and not app.exception
    assert app.get("download_button")[0].proto.disabled
    app.text_input(key="buy_step").set_value("20").run()
    assert not app.exception
    assert len(app.dataframe[1].value) == 500


def test_csv_preserves_entry_precision():
    data = inventory([calculate(Instrument(), Grid())]).to_csv(index=False)
    assert data.splitlines()[1].startswith("Buy,1,99.000,100.000,0.1,7900.")


def test_inventory_png_is_valid():
    png = inventory_image([calculate(Instrument(), Grid())], Instrument(), "USOILc", "USC", "USD")
    assert png.startswith(b"\x89PNG")
    assert len(png) > 1000
