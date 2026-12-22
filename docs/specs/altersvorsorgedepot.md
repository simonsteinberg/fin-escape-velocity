# Altersvorsorgedepot

## Purpose

The state-subsidised Altersvorsorgedepot: contributions, state support, payout and tax.

## Inputs and defaults

**Altersvorsorgedepot-specific fields** (see [Rules](#rules)): `avd_children` and
`avd_child_benefit_end_age` (the *user's* age when the Kindergeld ends; default
empty, which counts the children in every contribution year),
`avd_contribute_after_retirement` (keep paying in
between an early retirement and the payout start, default off),
`avd_payout_option` (`monthly`/`lump_sum`),
`avd_lump_sum_ratio` (at most 30%), `avd_payout_start_age` (65 to 70, default 67),
and `avd_payout_end_age` (at least 85, default 85). The depot holds a running
balance and takes a monthly contribution with its adaption. It has no
*unrealized gains* input, because gains inside it are not taxed separately.

**Altersvorsorgedepot** (`AVD_*`): all statutory figures used in [Rules](#rules), with
verbatim excerpts in
[docs/sources/altersvorsorgedepot.md](../sources/altersvorsorgedepot.md).

## Rules

The user must be eligible for the subsidy (§§ 10a, 79 EStG): mainly people with
compulsory statutory pension insurance, civil servants and equivalent groups, compulsory
members of professional pension schemes, and, below 67, the self-employed who file a tax
return. The app does not check this. The smaller allowance for indirectly eligible
spouses (at most 175 EUR) is not modelled.

**Contributions** run until retirement or the payout start, whichever comes first; with
`avd_contribute_after_retirement` they run until the payout start (see below). A plan
above 6,840 EUR a year is rejected. When the annual adaption grows past that amount,
each contribution year is capped at it and the asset row says from which forecast year
on, if that happens before the contributions stop. The adaption steps with the
contribution year, one month later than for the other asset types
([contributions.md](contributions.md#rules)), so all twelve payments of a contribution
year are equal.

**State support** is computed per contribution year on what was actually paid:

```
grundzulage  = 50% × min(paid, 360) + 25% × (min(paid, 1800) − 360, if positive)
kinderzulage = children × min(paid, 300)
bonus        = 200 once, if younger than 25 when the contribution year starts
tax refund   = max(0, tax saving of (min(paid, 1800) + grundzulage + kinderzulage)
                      − grundzulage − kinderzulage)
```

The **tax saving** is the difference of two taxes: with and without the deduction from the
taxable income of the tax year of the first payment of the contribution year
([income-tax.md](income-tax.md#use-in-the-forecast)). For a couple it is the saving of the
joint tax. If that payment falls into the retirement, there is no salary, so without other
taxable income there is no refund.

Below 120 EUR a year there is no allowance and no bonus. The allowances go into
the depot. The refund goes to the person, so it repays debt first and is then
credited to the ETF assets (or Cash), like an inheritance. The bonus stays out of
the refund formula (§ 10a Abs. 1 Satz 6 EStG). A depot that starts with money in
it gets no bonus, because its first contribution year has passed.

The asset row states what the first contribution year brings, computed by the
same functions as the forecast (`altersvorsorge.first_year_support`) from the
current age, the retirement age, the salary and the partner's income. The forecast also
counts other income of that year, so its refund can differ. The row says so when children are
entered without an end age for the Kindergeld, when that age is already reached, and when
there is no refund on top of the allowance.

**Contributions after an early retirement** (`avd_contribute_after_retirement`,
off by default). With the switch on, contributions continue from retirement until
the payout start. There is no salary left, so each one is taken from the active
regular Cash and ETF assets, [Cash first](withdrawals.md#cash-before-etf), never from a bAV or a Notgroschen
(except what it holds above its [buffer amount](notgroschen.md#rules)).
The sale goes through the same function as a withdrawal (`_sell_assets`), so it
costs capital-gains tax on top of the contribution. Without a retirement before
the payout start the switch changes nothing, and the row says so.

The order within such a month is:

1. one-time payments, then a monthly bAV payout and all other income,
2. living costs (the withdrawal need), then the surplus income,
3. the repayment of debt from earlier months ([debt.md](debt.md#rules)),
4. the Notgroschen refill,
5. purchases and loan payments,
6. the depot contribution,
7. the year settlement, if a contribution year ends,
8. growth, debt interest and the insolvency floor.

The contribution comes after everything the user has to pay, because it is
voluntary. It also comes after the refill: the emergency buffer is there for the
months in which money is short, and the depot is locked. Nothing is paid in while
there is debt; the row names this rule. Because ETF and Cash repay debt first,
contributions resume in the month in which they cover the rest of it. An investment
loan that is being repaid does not count as debt here. If the Cash and ETF assets cannot cover the contribution, they are used up and the depot gets exactly what is left after tax. So a contribution never
borrows in its own month. It does lock money away, though, which can bring a
later shortfall forward.

The contribution is an internal transfer like the Notgroschen refill
([notgroschen.md](notgroschen.md#rules)): `net_cashflow` shows only the living costs,
and the tax on the sale is in `taxes`. Annual adaption, the yearly maximum, the
contribution year and the state support do not notice the retirement: a year that began
with payments from the salary is completed with payments from the assets and settled
once. In the month of the payout start nothing is paid in, the last year is settled, and
the payout begins.

**Locked balance.** Withdrawals, purchases, loan payments and Notgroschen refills
never touch the depot, before or during the payout.

**Payout** has two options. With `monthly`, the whole capital is paid out in
monthly instalments. With `lump_sum`, up to 30% of the capital is paid out at
once in the first payout month and the rest in smaller instalments. The
instalment is `remaining capital / remaining months`, set at the start and
reviewed every twelve months. That is 100% where the law asks for at least 80%,
at a review interval shorter than the three years it allows. The rest keeps
earning the gain rate, and the last instalment pays out everything that is left,
so the depot is at exactly zero when the user reaches the end age. A monthly payout of a
[bAV](bav.md#rules) uses the same plan. A payout that
began before the forecast start continues without another one-time payment. A
plan that ends less than two months after the current age is rejected, because no
monthly payout would be left to simulate.

**Where the money goes.** In retirement, the monthly gross payout covers the need
(withdrawal, tax and insurance) that is left after all other income
([withdrawals.md](withdrawals.md#rules)). The rest, the one-time payment after its tax
([withdrawals.md](withdrawals.md#one-time-payments)), and before retirement everything above
the tax, is credited like the refund: it repays debt, and what remains goes to the ETF
assets by balance weight (in equal parts if all are empty), or to Cash without any ETF.
This happens before the growth step, so it earns that month's gain. The row says so.
Depot money is therefore never lost. An active depot without any ETF or regular Cash
asset to receive it is rejected, and so is a second active depot, because the subsidy is
granted per person.

**Tax on payouts.** Capital resting on subsidised contributions, allowances and
their gains is taxable in full (§ 22 Nr. 5 Satz 1 EStG), with the other income of the year
([income-tax.md](income-tax.md#use-in-the-forecast)). Contributions above 1,800 EUR a year, and years in which neither an
allowance nor a refund was granted, are tracked as unsubsidised capital: only
their gain is taxed, and only half of it once the contract has run for twelve
years (Satz 2 Buchstabe c). Each payout contains both kinds in proportion.

**Simplifications** and the direction in which they err:

| Simplification | Effect on the forecast |
|---|---|
| A contribution year is twelve payments from the forecast start, not a calendar year. | Small, either way; the ages for the bonus and the Kindergeld are checked at the start of that year. |
| The first payment falls one month after the forecast start and the month of the stop has none, so the last contribution year is short: eleven payments when the contributions stop on a full year. | Slightly too low: 150 EUR a month brings 502.50 EUR of allowance in that year instead of 540 EUR, and 10 EUR a month falls below the 120 EUR minimum. |
| One Kindergeld end age applies to all children. | Too high if you enter the age for the youngest child, too low for the oldest. |
| Allowances and refund are credited at the end of the contribution year; in reality they arrive after an application or a tax return. | Slightly too high. |
| The allowances and limits stay nominal for the whole forecast. | Follows current law; lower real value over time. |
| With contributions after an early retirement, the state support is assumed to continue. Legally it generally requires eligibility, for example compulsory statutory pension insurance (§§ 10a, 79 EStG). | Too high if the user is no longer eligible. |
| A starting balance counts as fully subsidised. | Tax too high if part of it was not. |
| The forecast start counts as the date the contract was signed. | Tax on unsubsidised gains too high for a contract that is older. |
| Contributions without support are reclassified without their gains of the same year. | Tax marginally too high. |
| The refund uses the income of the tax year of the first payment, though the contributions may belong to two tax years. | Small, either way. Too high for a contribution year that begins before the retirement and ends after it, because all of it counts next to the salary. |
| One constant gain rate, also in the payout phase. | Too high if the depot is moved to safer assets with age, as the standard depot does. |
| The payout cannot start before 65, although the law allows it with an earlier statutory pension. | None for other users. |
| Two contracts are legal but only one depot can be active. | Contributions above 6,840 EUR a year cannot be modelled. |

## Requirements

- **AVD-01** Altersvorsorgedepot: a locked, subsidised pension depot with yearly
  Grundzulage, Kinderzulage and one-time bonus, an optional § 10a tax refund, the legal
  contribution maximum, and a payout plan either in monthly instalments only or with a
  one-time payment of up to 30% plus smaller instalments. Monthly gross payouts pay for
  the need; the one-time payment after its tax and any surplus are credited to the other
  assets.
- **AVD-02** An Altersvorsorgedepot can keep taking contributions between an early
  retirement and its payout start. They are raised from ETF and regular Cash assets
  only, taxed like any sale, after living costs, buffer refill, purchases and loan
  payments, and never by borrowing. Off by default.
- **AVD-03** The allowance is 0 at 119 EUR, 60 EUR at 120 EUR, 180 EUR at 360 EUR and
  540 EUR from 1,800 EUR of own contributions a year; the child allowance ends with the
  Kindergeld; the bonus is paid once; the refund
  is the tax saving of the real tariff above the allowances: 1,800 EUR in the 42% zone
  refund 443 EUR without surcharge.
- **AVD-04** With either payout option the depot is at exactly zero when the user
  reaches the plan end age, for positive, zero and negative gain rates; before that,
  nothing but its own payout plan reduces it.
- **AVD-05** Without growth, every monthly change in total wealth equals
  `net_cashflow + depot_subsidy − taxes − social_insurance`, so no contribution, allowance or payout of an
  Altersvorsorgedepot is lost or counted twice.
- **AVD-06** Saved states and profiles from before the Altersvorsorgedepot load with
  unchanged assets and unchanged results.
- **AVD-07** With contributions after retirement switched off, or without a retirement
  before the payout start, every result equals the one without the feature. Saved rows
  without the field, or with an invalid value, load as off.
- **AVD-08** Switched on, contributions end at the payout start; each raises the depot
  by exactly the net sale proceeds, leaves bAV and Notgroschen (up to its buffer
  amount) untouched, is reduced to
  what ETF and Cash cover, and is skipped while there is debt. A contribution year that
  spans the retirement gets one full settlement.
- **AVD-09** The whole one-time payment, less the additional tax that it causes, is in the
  ETF assets in the first payout month and earns that month's gain, before and in retirement, with one or several ETFs and with empty ones; debt is
  repaid first.

## Out of scope

- No lifelong annuity (*Leibrente*) from an Altersvorsorgedepot: it needs an
  insurer's annuity factor. Only the payout plan (*Auszahlungsplan*) is modelled.
- No early withdrawal (housing, *schädliche Verwendung*) and no inheritance of an
  Altersvorsorgedepot.

## Sources

The legal basis is collected in
[docs/sources/altersvorsorgedepot.md](../sources/altersvorsorgedepot.md).
