# Grid inventory planner

A standalone Streamlit port of `Universal_Grid_Inventory_V3_Oil.xlsm`. The app computes buy and sell grids, displays the active order inventory and price ladder, and exports the active orders to CSV. It needs no Excel installation, workbook upload, trading account or data feed.

## Run locally

Use Python 3.11. From the project root in Windows PowerShell, run the following commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

On macOS or Linux, use `.venv/bin/python` in place of `.\.venv\Scripts\python.exe`. Open the local URL printed by Streamlit.

## Deploy on Streamlit Community Cloud

1. Commit and push `app.py`, `calculator.py`, `views.py`, `styles.css`, `requirements.txt` and `.streamlit/config.toml` to your GitHub repository. The tests and this README can be included. The source workbook is excluded from Git.
2. In [Streamlit Community Cloud](https://share.streamlit.io/), choose **Create app** and select the existing GitHub app option.
3. Use the repository `NarasetS/WA_GridCalculator`, branch `main` and entrypoint `app.py` if deploying from this checkout's configured remote.
4. In **Advanced settings**, select Python 3.11. Save and deploy. No secrets are required.
5. Check the initial results against the example below. See the [Streamlit deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) for access and deployment options.

## Use the planner

Edit sidebar values and press Enter or move focus to recalculate. The default example uses USOILc, 10 base units per lot, 3 price digits and 100 USC per USD. Changing the symbol or currency label does not fetch broker data. Update the prices, tick size, volume step, leverage and currency conversions separately. **Reset to defaults** restores the original buy example.

| Default buy result | Expected value |
| --- | ---: |
| Orders | 10 from 99.000 to 90.000 |
| Total volume | 1.0 lot |
| Weighted entry | 94.500 |
| Gross TP per order | 100 USC |
| Loss at liquidation | 74,500 USC |
| Used margin | 20 USC |
| Required capital | 81,983 USC or 819.83 USD |

**Overview** shows capital and entry prices. **Inventory** lists each active order, including its original level, entry, take profit, lots, loss and margin. **Export CSV** downloads that inventory with monetary values in account units. **Price map** preserves level spacing and displays zone and liquidation boundaries. **Guide** explains the inputs and calculations.

## Workbook mapping and assumptions

- `calculator.py` implements Planner rows 4–42 and Inventory rows 5–504. Entry and take-profit prices use decimal half-up rounding. Point size follows the Guide's 10^(-digits) rule. The input range supports 0–12 price digits. Anchors and spacing must fit whole points and broker ticks to avoid creating duplicate rounded entries.
- The first candidate is one grid interval from the anchor. Each side allows 500 candidates, including levels outside the inclusive zone. An empty grid has zero capital and no TP percentage.
- The workbook's sell inputs are blank and its sell summary lacks the gross TP and required capital formulas. **Sell** starts with an illustrative reflection of the oil buy prices around 100, with a 100–110 zone and liquidation at 180. Sell fills use the workbook's sell inventory formulas. The summary applies the same funding rule to each side.
- The oil Planner supplies the defaults. The gold example mentioned in the original Guide describes a different instrument.
- Enter a target of 150 for 150% and a buffer of 10 for 10%. The displayed loss includes round-trip costs per lot in account units. Slippage is measured in points and moves the exit against each side. Both values default to zero. Enter estimates for commissions, spread, swap and slippage under **Costs & buffer**.
- Price-based margin uses the adjusted exit, quote conversion, contract size and leverage. Fixed margin uses a broker-provided amount per lot in major currency. The multiplier, lots and units per major currency apply to both.
- Side capital equals (loss + used margin × target fraction) × (1 + buffer fraction). Two-sided capital adds the independent allocations. Gross TP per order uses the configured distance before price rounding or costs. Its percentage uses that side's required capital as the denominator.
- This is a static scenario calculator. It assumes all orders fill and stay open. Liquidation is a user-entered boundary. The app does not model execution timing, broker stop-outs, tiered margin, nonlinear contracts or hedge offsets. It places no trades.

## Verification and model review

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q
```

The suite checks the default results with independent expectations. When the original workbook is present, a read-only XML check also compares the saved Planner outputs and all active Inventory rows. That one test is skipped on a clean clone without the workbook.

| Review area | Finding |
| --- | --- |
| Look-ahead bias | No historical sequence or future observations enter the model. The exit is a scenario input. |
| Data leakage | There is no training set or shared cache. Inputs stay in Streamlit session state. |
| Prices and returns | Linear loss uses price differences. TP as a fraction of capital is a scenario ratio, with no time horizon. |
| Transaction costs | Both directions include costs and slippage. The app flags zero assumptions. |
| Hedge ratios | The app estimates no hedge ratio and gives no credit for offsetting exposure. |
| Overfitting | There is no fitting, parameter search or historical performance claim. |
| Tests | Coverage includes workbook parity, both directions, sizing, precision, costs, conversions, margin modes, limits, invalid inputs, session changes and CSV. |
| Documentation | The in-app guide and this file document defaults, units, missing sell cells and model limits. |
