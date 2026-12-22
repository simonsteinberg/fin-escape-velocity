# Architecture

What the code and the [area specs](specs/README.md) do not show at a glance. The module
table is in [CLAUDE.md](../CLAUDE.md#modules).

## Monthly step order

`forecast_wealth()` runs small step functions over a shared mutable `_MonthlyState`,
with an immutable `_EngineParams`. The order matters: a step sees what the earlier ones
left. Check it against `forecast_wealth` before you change it.

1. `_receive_inheritances`: tax an inheritance due this month and credit its net proceeds
   as a one-time payment ([withdrawals.md](specs/withdrawals.md#one-time-payments)).
2. The income of the month:
   - `_apply_contributions` *(before retirement)* and `_settle_depot_year`.
   - `_plan_tax_year` *(first month and every birthday)*: fix all income of the coming year
     of age and what is withheld from it in each month. It can look ahead because pensions,
     jobs and payouts start only on a birthday, and nothing else changes the balance of a
     bAV or a depot during its payout. It runs after the contributions, which still count
     for a payout.
   - `_apply_one_time_payouts` takes a bAV paid out at once and the one-time payment of a
     depot out of their balances, books the additional tax they bear and credits the rest.
   - `_apply_bav_payout` and `_apply_depot_payout` take the monthly gross payouts out of
     their balances.
   - `_apply_income` books the tax and the contributions of the month (`_apply_charges`),
     pays the need (net withdrawal, tax and insurance) from the regular gross income first,
     then from what a one-time payment could not place, then from the assets, and credits the surplus
     ([withdrawals.md](specs/withdrawals.md#surplus-income)). Before retirement the
     withdrawal is zero.

   An Altersvorsorgedepot
   contribution after retirement and its year settlement run after step 5 instead
   ([altersvorsorgedepot.md](specs/altersvorsorgedepot.md#rules)).
3. `_repay_debt` (both phases): repay debt from earlier months out of ETF and Cash,
   including what a Notgroschen holds above its buffer amount. It
   comes before steps 4 and 5 because debt is expensive and the refill is voluntary
   ([debt.md](specs/debt.md#decisions)).
4. `_apply_notgroschen_topup` *(in retirement)*: refill the protected Cash
   buffer from the ETFs up to its buffer amount.
5. `_apply_investments`: pay for a purchase due this month and service a financed
   investment loan. Debt caused here is repaid from the next month on.
6. `_apply_growth`: compound each balance by its monthly rate and withhold the tax on the
   interest of Cash (`_withhold_interest_tax`). It comes after all sales of the month, so
   these use the yearly allowance first ([etf-and-tax.md](specs/etf-and-tax.md#allowance)).
7. `_apply_debt_interest`, then `_apply_insolvency_floor`: compound the remaining debt
   and cap it ([debt.md](specs/debt.md#rules)). Capping the carried state, not only
   the output row, is what stops a capped debt from compounding.

### Shared helpers

- `_available_balance` is how much of an asset a draw may take. It is the one place that
  protects a Notgroschen. Every list of source assets for `_sell_assets` is built with it.
- `_sell_assets` is the one place that raises money from assets, and the only one that puts
  Cash before the ETFs. A draw that must not use Cash passes ETFs only (the refill).
- `_draw_from_assets` raises money for `_apply_income` and `_apply_investments`:
  Cash before ETF, gross-up, tax, then borrow the
  shortfall. A purchase therefore costs exactly what a withdrawal of the same size
  costs. Do not write a second path for this.
- `_apply_notgroschen_topup` never borrows. It sells through `_sell_assets` too, but only
  if the ETFs cover the whole refill after tax.
- `_repay_debt` and the depot contribution after retirement never borrow. They use
  `_move_out_of_etf_and_cash`, which sells through `_sell_assets` and books the sale as
  an internal transfer (no `net_cashflow`, only the tax lowers wealth).
- `_credit_to_portfolio` is the one place that hands money to the user: it repays debt
  and invests the rest. It returns what it could not place, so that the caller reports
  it as uninvested instead of losing it.
- `_credit_one_time` is the one place that credits a one-time payment and books its uses.
  What finds no ETF or regular Cash asset waits in `state.unplaced` for `_apply_income` of
  the same month.
- `altersvorsorge.plan_instalment` is the monthly payout plan that an
  Altersvorsorgedepot and a bAV share.
- `tax_year.year_charges` is the only place that turns income into tax and contributions.
  Payout and pension steps move gross amounts. It is a pure, cached function, because the
  retirement search asks for the same years again and again. A new kind of income needs a
  field in `tax_year.MonthIncome`.
- Every step books what it moves into `state.flows` (`cashflow.MonthFlows`). A new step
  or a new kind of payment needs its booking there, or the check of
  [cashflow.md](specs/cashflow.md#rules) fails. Book the amount where the money moves
  and never derive it from the change of the total.

### Two ways to run it

`forecast_wealth()` returns the wealth frame. `explain_forecast()` returns the same
frame plus the monthly cashflows and the one-time payments, all from one simulation. The retirement search and
`forecast_wealth()` run without the records (`records_flows=False`), which keeps them
almost as fast as before (5 to 8% slower, about 20 ms per search). The tax of every year
makes a search about 1.7 to 2 times as slow (default example: 0.43 instead of 0.26
seconds), which is why `year_charges` remembers its results.

## Extension rules

- A new monthly adjustment is a new pipeline step, not an edit to a monolithic loop.
- A new asset type is handled in the relevant step functions and the UI rows, not by
  branching everywhere.
- Tax parameters come from `config.json`; an alternative tax regime is a config and
  dataclass swap.
- Inputs and outputs are frozen dataclasses and enums. Illegal states are rejected at
  validation time.

## Non-goals

- No Monte-Carlo modelling. The scenario of the total
  ([uncertainty.md](specs/uncertainty.md#rules)) is one more deterministic run and
  says nothing about probability.
- No FX conversion: the currency field is a display label.
- No accounts or server sessions. Several people use named settings profiles behind
  the `ProfileStore` interface (local disk today).
- No market data: all inputs are user-supplied or configured.

## Default scenario

With no saved state, the web app and the CLI start from the same example
(`ui_state.default_asset_rows`, `cli.build_default_assets`; the values are in the code).
It shows one entry of every kind (a savings plan, a protected buffer, a windfall, a
planned purchase), so a first-time user sees a working forecast and not an empty form.
Change both builders together.

## Limits of `spec-check`

A test names the requirements it checks with `@pytest.mark.spec("TAX-01")`.
[`.tasks/spec_check.py`](../.tasks/spec_check.py) reads the markers from the test
source without running anything. It fails when a requirement has neither a test nor a
place in [untested.md](specs/untested.md), and when a marker or that list names an
unknown ID. It cannot judge whether a test really checks the requirement, and it
counts a marker on a test that pytest skips or never collects (for example one nested
in a function). The review has to catch that.

## Tests that need more than `mise run test`

- `tests/finev/test_e2e.py` launches `python -m finev.cli` and `python -m finev.app` as
  real subprocesses and checks the output and that the server serves the page. Run it
  with `mise run test-e2e`.
- `tests/finev/test_ui_browser.py` drives the page in headless Chromium. It needs
  `mise run install-browsers` and is skipped where the browser is missing, which includes
  CI.

## German terms the specs do not explain

| Term | Meaning |
|---|---|
| **Abgeltungssteuer**, **Soli** | Flat capital-gains tax and its surcharge on ETF gains and Cash interest. |
| **Sparerpauschbetrag** | Yearly tax-free allowance on capital gains and interest. |
| **Teilfreistellung** | Partial exemption of equity-fund gains. |
| **bAV** | Betriebliche Altersvorsorge, occupational pension. |
| **DRV** | Deutsche Rentenversicherung, the state pension. |
| **VBLklassik** | Public-sector occupational pension of the VBL, paid as a lifelong, fully taxed annuity. |
| **Altersvorsorgedepot** | State-subsidised private pension depot without capital guarantee, from 2027. |
| **Zulagen** | State allowances paid into the depot (Grund-, Kinderzulage, bonus under 25). |
| **Günstigerprüfung** | Tax-office check that refunds the part of the § 10a saving above the allowances. |
| **Erbschaftsteuer**, **Freibetrag** | Inheritance tax and its allowance, by heir class. |
| **Notgroschen** | Emergency buffer held in Cash. |
| **Privatinsolvenz** | Personal insolvency; here the floor for negative wealth. |
