# ETF and capital-gains tax

## Purpose

Capital-gains tax on ETF withdrawals and on the interest of Cash, and the cost basis.

## Inputs and defaults

**ETF tax** — effective rate = `abgeltungssteuer × (1 + soli + kirchensteuer)`
(currently 25% × 1.055 = **26.375%**); taxable share = `1 − teilfreistellung`
(currently **70%**); annual allowance (Sparerpauschbetrag) = **€1,000**, shared by ETF gains
and interest.

**Tax on interest**: the same effective rate and the same allowance, but no Teilfreistellung:
interest is taxable in full. The legal basis is in
[docs/sources/capital-gains-tax.md](../sources/capital-gains-tax.md).

## Rules

### ETF sales

Applies only to the ETF gains portion of a withdrawal:

- gains ratio (per ETF, balance > 0): `max(0, (balance − cost_basis) / balance)`
- taxable gains: `gains_portion × taxable_share` (×0.70)
- what is left of the annual allowance (€1,000) is consumed first; only the excess is taxed
- tax: `taxable_after_allowance × effective_rate` (×0.26375)

A market loss never lowers the cost basis. Only a withdrawal or another sale does, in
proportion to the amount taken out.

### Interest on Cash

Every active Cash account, also a Notgroschen, earns interest each month, before and in
retirement. Of the interest above zero:

- it uses what is left of the annual allowance; only the excess is taxed
- tax: `interest_after_allowance × effective_rate` (×0.26375)
- the tax is withheld from the interest, so it lowers the balance of that account at once.
  Several accounts share the allowance and the tax in proportion to their interest of the
  month.
- an account with zero or negative interest pays no tax, and its loss does not lower the
  taxable interest of another account

> 80,000 EUR at 1% a month earn 800 EUR in the first month, all below the allowance. The
> 808 EUR of the second month are 608 EUR above it, so 160.36 EUR are withheld.

The tax is in the column `taxes`. It is no spending and no part of the need
([cashflow.md](cashflow.md#sources-of-the-living-costs)). Gains of an ETF are taxed only when
it is sold, and the growth of a bAV and an Altersvorsorgedepot only as payout.

### Allowance

ETF sales and interest share one allowance, first come, first served: in each month the sales
come before the interest. It resets at the start of each year of age. The order changes who
pays the tax and when, but both have the same rate.

### Simplifications

| Simplification | Effect |
|---|---|
| Interest is credited and taxed every month, also if a bank does it less often | Tax slightly too early |
| A loss of an ETF sale is not set against interest or other gains | Tax too high |

One allowance also for a couple, and no check for a lower personal rate:
[income-tax.md](income-tax.md#simplifications).

## Decisions

- **The tax comes out of the interest.** A bank does the same. Rejected: paying it from all
  assets like a cost, because that would sell ETF shares for it and cause more tax.
- **First come, first served.** Rejected: planning the allowance for the whole year, because
  the sales of later months are not known yet and the tax of the year is nearly the same.
- **No switch and no own rate.** The rate and the allowance follow from the law and are
  already in `config.json`.

## Requirements

- **TAX-01** German ETF capital-gains tax (26.375% on 70% of gains) with the €1,000
  annual allowance; net cashflow reflects tax; withdrawals are grossed up to the net
  target.
- **TAX-02** ETF withdrawal tax matches the [Rules](#rules) (allowance before tax); net
  cashflow reflects the deduction.
- **TAX-03** Cost basis updates correctly on contribution and proportionally on
  withdrawal.
- **TAX-04** Interest above zero on every active Cash account, also a Notgroschen, is taxed at
  the effective rate without Teilfreistellung, before and in retirement. It shares the yearly
  allowance with the ETF sales, first come, first served. Growth of other assets is not
  taxed this way.
- **TAX-05** The tax on interest is withheld from the balance of the account that earns it. It
  is in `taxes`, but not in `net_cashflow`.
