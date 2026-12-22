# Area specs

Each file describes what the app does in one area today: rules, decisions and
requirements. The engine's step order is in [ARCHITECTURE.md](../ARCHITECTURE.md). New
files start from the [spec template](../templates/spec.md).

## Areas

| Spec | ID prefix | Subject |
|---|---|---|
| [Forecast basics](forecast.md) | `FCST` | User profile, assets in general, horizon, growth, asset activation, input validation and the output columns. |
| [Contributions](contributions.md) | `CONT` | Monthly contributions before retirement and their annual adaption. |
| [ETF and capital-gains tax](etf-and-tax.md) | `TAX` | Capital-gains tax on ETF withdrawals and on the interest of Cash, and the cost basis. |
| [Withdrawals](withdrawals.md) | `WDR` | The monthly withdrawal target in retirement and how the assets pay for it. |
| [Living costs and yearly check](cashflow.md) | `FLOW` | Who pays for the living costs in each year, and what changes the wealth of a year. |
| [State pension](state-pension.md) | `PENS` | The statutory state pension (DRV). |
| [bAV (occupational pension)](bav.md) | `BAV` | Monthly or one-time payout of an occupational pension. |
| [VBLklassik pension](vblklassik.md) | `VBL` | The VBLklassik occupational pension of the public sector. |
| [Part-time income](part-time-income.md) | `JOB` | Income from part-time work during a chosen period. |
| [Altersvorsorgedepot](altersvorsorgedepot.md) | `AVD` | The state-subsidised Altersvorsorgedepot: contributions, state support, payout and tax. |
| [Income tax and social contributions](income-tax.md) | `INC` | Income tax and health, care and social insurance of every year of the forecast, and the calculators behind them. |
| [Inheritance](inheritance.md) | `INH` | Inheritance events and Erbschaftsteuer. |
| [Investments (planned purchases)](investments.md) | `INV` | Planned purchases, paid at once or financed by a loan. |
| [Notgroschen (protected emergency buffer)](notgroschen.md) | `NOTG` | A Cash asset that is kept as an emergency buffer. |
| [Debt and Privatinsolvenz (negative total wealth)](debt.md) | `DEBT` | What happens when the assets cannot cover the withdrawals, and how the debt is repaid. |
| [Scenario of the total](uncertainty.md) | `SCEN` | One scenario with a slider per number input, and how the web app shows its total. |
| [When can I retire?](retirement-finder.md) | `RET` | The earliest retirement age and the highest withdrawal without borrowing for living costs. |
| [Web app](web-ui.md) | `UI` | The NiceGUI page: layout, chart, theme, help, disclaimer, languages and CSV export. |
| [Saved state and settings profiles](saved-state.md) | `SAVE` | What the web app stores on disk: the autosaved working state and the named settings profiles. |

## Requirement IDs

An ID such as `TAX-01` belongs to one requirement for good: it is neither
renumbered nor reused. A requirement is written in one spec only, and other
specs link to it.

## Requirements and tests

Every requirement needs a test that would fail if the requirement were broken. The
test names it with a marker, which takes one or more IDs:

```python
@pytest.mark.spec("TAX-01", "TAX-02")
def test_etf_withdrawal_applies_tax_on_gains() -> None: ...
```

`mise run spec-check` compares the specs with the markers. Older requirements
without a test are on the list in [untested.md](untested.md), which may only get
shorter. The same file names the parts of tested requirements that no marked test
covers.

Write a requirement as `- **TAX-01** text` under `## Requirements`. Bold type is for
that place only: elsewhere in a spec, write the ID without it.

To find the tests of a requirement, search `tests/` for its ID.

## Old and new IDs

The specs replace `docs/DESIGN_AND_REQUIREMENTS.md`, which numbered functional
requirements (FR) and acceptance criteria (AC) across all areas. It used AC12
twice, for two different criteria.

| Old ID | New ID | Spec |
|---|---|---|
| FR1 | FCST-01 | [forecast.md](forecast.md#requirements) |
| FR2 | CONT-01 | [contributions.md](contributions.md#requirements) |
| FR3 | WDR-01 | [withdrawals.md](withdrawals.md#requirements) |
| FR4 | TAX-01 | [etf-and-tax.md](etf-and-tax.md#requirements) |
| FR5 | FCST-02 | [forecast.md](forecast.md#requirements) |
| FR6 | WDR-02 | [withdrawals.md](withdrawals.md#requirements) |
| FR7 | BAV-01 (removed, see BAV-05 to BAV-08) | [bav.md](bav.md#requirements) |
| FR8 | PENS-01 | [state-pension.md](state-pension.md#requirements) |
| FR9 | INH-01 | [inheritance.md](inheritance.md#requirements) |
| FR10 | FCST-03 | [forecast.md](forecast.md#requirements) |
| FR11 | FCST-04 | [forecast.md](forecast.md#requirements) |
| FR12 | DEBT-01 | [debt.md](debt.md#requirements) |
| FR13 | DEBT-02 | [debt.md](debt.md#requirements) |
| FR14 | SAVE-01 | [saved-state.md](saved-state.md#requirements) |
| FR15 | VBL-01 | [vblklassik.md](vblklassik.md#requirements) |
| FR16 | UI-01 | [web-ui.md](web-ui.md#requirements) |
| FR17 | CONT-02 | [contributions.md](contributions.md#requirements) |
| FR18 | INV-01 | [investments.md](investments.md#requirements) |
| FR19 | NOTG-01 | [notgroschen.md](notgroschen.md#requirements) |
| FR20 | AVD-01 | [altersvorsorgedepot.md](altersvorsorgedepot.md#requirements) |
| FR21 | UI-02 | [web-ui.md](web-ui.md#requirements) |
| FR22 | RANGE-01 (removed, see SCEN-01) | [uncertainty.md](uncertainty.md#requirements) |
| FR23 | AVD-02 | [altersvorsorgedepot.md](altersvorsorgedepot.md#requirements) |
| FR24 | UI-03 | [web-ui.md](web-ui.md#requirements) |
| AC1 | FCST-05 | [forecast.md](forecast.md#requirements) |
| AC2 | CONT-03 | [contributions.md](contributions.md#requirements) |
| AC3 | WDR-03 | [withdrawals.md](withdrawals.md#requirements) |
| AC4 | TAX-02 | [etf-and-tax.md](etf-and-tax.md#requirements) |
| AC5 | WDR-04 | [withdrawals.md](withdrawals.md#requirements) |
| AC6 | TAX-03 | [etf-and-tax.md](etf-and-tax.md#requirements) |
| AC7 | FCST-06 | [forecast.md](forecast.md#requirements) |
| AC8 | WDR-05 | [withdrawals.md](withdrawals.md#requirements) |
| AC9 | BAV-02 (removed, see BAV-05 to BAV-08) | [bav.md](bav.md#requirements) |
| AC10 | PENS-02 | [state-pension.md](state-pension.md#requirements) |
| AC11 | PENS-03 | [state-pension.md](state-pension.md#requirements) |
| AC12, first entry (listed after AC3: Privatinsolvenz floor) | DEBT-03 | [debt.md](debt.md#requirements) |
| AC12, second entry (listed after AC11: read-only pension figures) | PENS-04 | [state-pension.md](state-pension.md#requirements) |
| AC13 | FCST-07 | [forecast.md](forecast.md#requirements) |
| AC14 | BAV-03 | [bav.md](bav.md#requirements) |
| AC15 | INH-02 | [inheritance.md](inheritance.md#requirements) |
| AC16 | SAVE-02 | [saved-state.md](saved-state.md#requirements) |
| AC17 | VBL-02 | [vblklassik.md](vblklassik.md#requirements) |
| AC18 | UI-04 | [web-ui.md](web-ui.md#requirements) |
| AC19 | CONT-04 | [contributions.md](contributions.md#requirements) |
| AC20 | INV-02 | [investments.md](investments.md#requirements) |
| AC21 | NOTG-02 | [notgroschen.md](notgroschen.md#requirements) |
| AC22 | NOTG-03 | [notgroschen.md](notgroschen.md#requirements) |
| AC23 | PENS-05 | [state-pension.md](state-pension.md#requirements) |
| AC24 | AVD-03 | [altersvorsorgedepot.md](altersvorsorgedepot.md#requirements) |
| AC25 | AVD-04 | [altersvorsorgedepot.md](altersvorsorgedepot.md#requirements) |
| AC26 | AVD-05 | [altersvorsorgedepot.md](altersvorsorgedepot.md#requirements) |
| AC27 | AVD-06 | [altersvorsorgedepot.md](altersvorsorgedepot.md#requirements) |
| AC28 | UI-05 | [web-ui.md](web-ui.md#requirements) |
| AC29 | RANGE-02 (removed, see SCEN-02) | [uncertainty.md](uncertainty.md#requirements) |
| AC30 | RANGE-03 (removed, see SCEN-03) | [uncertainty.md](uncertainty.md#requirements) |
| AC31 | RANGE-04 (removed, see SCEN-05) | [uncertainty.md](uncertainty.md#requirements) |
| AC32 | AVD-07 | [altersvorsorgedepot.md](altersvorsorgedepot.md#requirements) |
| AC33 | AVD-08 | [altersvorsorgedepot.md](altersvorsorgedepot.md#requirements) |
| AC34 | AVD-09 | [altersvorsorgedepot.md](altersvorsorgedepot.md#requirements) |
| AC35 | UI-06 | [web-ui.md](web-ui.md#requirements) |
