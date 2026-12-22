# ETF and capital-gains tax

## Purpose

Capital-gains tax on ETF withdrawals and the cost basis.

## Inputs and defaults

**ETF tax** — effective rate = `abgeltungssteuer × (1 + soli + kirchensteuer)`
(currently 25% × 1.055 = **26.375%**); taxable share = `1 − teilfreistellung`
(currently **70%**); annual allowance = **€1,000**.

## Rules

Applies only to the ETF gains portion of a withdrawal:

- gains ratio (per ETF, balance > 0): `max(0, (balance − cost_basis) / balance)`
- taxable gains: `gains_portion × taxable_share` (×0.70)
- the annual allowance (€1,000) is consumed first each calendar year; only the
  excess is taxed
- tax: `taxable_after_allowance × effective_rate` (×0.26375)

The allowance resets at the start of each forecast year.

A market loss never lowers the cost basis. Only a withdrawal or another sale does, in
proportion to the amount taken out.

## Requirements

- **TAX-01** German ETF capital-gains tax (26.375% on 70% of gains) with the €1,000
  annual allowance; net cashflow reflects tax; withdrawals are grossed up to the net
  target.
- **TAX-02** ETF withdrawal tax matches the [Rules](#rules) (allowance before tax); net
  cashflow reflects the deduction.
- **TAX-03** Cost basis updates correctly on contribution and proportionally on
  withdrawal.
