# Income tax and social contributions

## Purpose

A calculator for German income tax, solidarity surcharge, social contributions and the
gross pay of a job. The forecast does not use it yet: it still works with the tax rates
that the user enters.

## Inputs and defaults

All values are the law of 2026 and live in [`config.json`](../../src/finev/config.json):
`EST_*` for the income tax and `SV_*` for the contributions. The surcharge rate and the
church tax rate are the existing `ETF_SOLIDARITAETSZUSCHLAG` (5.5%) and `ETF_KIRCHENSTEUER`
(0%). Excerpts of the law are in [docs/sources/income-tax.md](../sources/income-tax.md).

| Input | Meaning | Default |
|---|---|---|
| `status` | Filing as single or married (joint assessment) | single |
| `childless` | Pays the childless surcharge of care insurance | no |
| `pension_insured` | The job pays into the pension insurance | yes |
| `index` | Factor on all euro limits | 1 |

Tax functions take euros per year, contribution functions euros per month.

## Rules

**Tax.** `income_tax` applies the tariff to the taxable income. A couple pays twice the
tax on half of its joint income. `total_tax` adds the surcharge, which is zero up to a tax
of 20,350 EUR (couples 40,700 EUR) and then rises by 11.9% of the tax above it until it
reaches 5.5% of the tax, and the church tax. The tax saving of a deduction is the
difference of two such totals.

**Taxable income of one person:**

```
  wages − 1,230                              (not below 0)
+ state pension − its tax-free amount
+ taxable part of VBL, bAV and depot payouts
− 102                                        (once for all pensions and payouts)
− 36
− deductible contributions
```

The result may be negative. Couples add both results.

| Income | Taxable part | Allowance |
|---|---|---|
| State pension | Share by the year in which the pension starts: 84% in 2026, 100% from 2058. The tax-free rest is fixed in euros for life, so later increases are taxed in full. | 102 EUR |
| bAV from untaxed contributions | Whole payout, pension or lump sum | shared 102 EUR |
| Subsidised Altersvorsorgedepot payouts | Whole payout | shared 102 EUR |
| VBLklassik pension | The part from untaxed contributions in full, the rest only with the Ertragsanteil (17% for a start at 67) | shared 102 EUR |

The allowance for civil service pensions (Versorgungsfreibetrag, § 19 Abs. 2 EStG) does not
apply to any of them, because they are income under § 22 EStG.

**VBLklassik.** The share from untaxed contributions differs from person to person. The VBL
states it when the pension starts. The forecast taxes the whole pension today
([vblklassik.md](vblklassik.md#rules)), which is wrong for pensions that come partly from
taxed contributions and then gives too much tax.

**Deductible contributions.** Pension contributions count in full. Health (less 4% for
employees, for the sick pay part) and care insurance count in full. Unemployment insurance
and the 4% count only as far as all contributions besides the pension stay below 1,900 EUR.

**Contributions of employees**, on the gross wage G up to the ceilings (8,450 EUR for
pension and unemployment, 5,812.50 EUR for health and care):

| Wage a month | Employee pays |
|---|---|
| up to 603 EUR (mini-job) | 3.6% pension. Below 175 EUR the base stays 175 EUR and the employee also pays what the employer's 15% leaves open. No tax. |
| up to 2,000 EUR (transition range) | Half the rates on a total base, less the employer's half on the wage. It starts near 0 at 603 EUR and reaches the full share at 2,000 EUR. |
| above | 9.3% pension, 1.3% unemployment, 8.75% health, 1.8% care |

The childless surcharge (0.6%) is paid by the employee alone, in the transition range on
the total base. A mini-job counts **with** pension contributions, because that is the rule
unless the employee opts out. With `pension_insured` off (after the regular retirement age
with a full pension) there are no pension and unemployment contributions.

**Contributions of pensioners** with compulsory insurance (KVdR):

| Income | Health | Care |
|---|---|---|
| State pension | 8.75% | 3.6% |
| VBL and bAV together, up to 197.75 EUR a month | 0 | 0 |
| VBL and bAV together, above | 17.5% of the part above 197.75 EUR | 3.6% of the whole amount |
| Altersvorsorgedepot payouts | 0 | 0 |

The state pension uses up the ceiling first. How a pension is taxed makes no difference
for the contributions.

**Net to gross.** `gross_monthly_pay` returns the **smallest gross pay that leaves at least
the wanted net pay**. Net pay rises with gross pay, except at the mini-job limit, where tax
and all contributions start:

- If no gross pay leaves exactly the wanted net, it returns the next one that leaves more.
  Example: single without other income, 590 EUR net. A mini-job leaves at most 581.29 EUR
  and 603.01 EUR gross leave 603.01 EUR, so the result is 603.01 EUR.
- If a mini-job and a regular job leave the same net, which happens with other income, it
  returns the mini-job.

**Index.** All limits, allowances and tariff zones scale with `index`. If income grows by
the same factor, the tax and contribution rates stay the same. The taxable share of the
state pension does not depend on it and follows the start year.

### Simplifications

| Simplification | Effect |
|---|---|
| Taxable income and tax are not rounded down to whole euros | Tax too high by less than 2 EUR a year (couples 4 EUR) |
| No Altersentlastungsbetrag (§ 24a EStG) for people above 64 | Tax too high on wages and fully taxed payouts. The relief ends for people who turn 64 from 2057 on. |
| Church tax is not deducted as a special expense | Tax too high if a church tax rate is set |
| No child discount in care insurance (0.25 points for the 2nd to 5th child under 25) | Contributions too high for these parents |
| Higher employee share of care insurance in Saxony ignored | Contributions too low there |
| Average additional health rate instead of the rate of the user's fund | Either way |
| Everybody has compulsory statutory health insurance | Too low for voluntary members, who also pay on other income. Wrong for private insurance. |
| Pensioners with a job: ceilings apply to pensions and wage separately | Contributions too high above the ceiling |
| Employed pensioners pay the full health rate, though without sick pay it is lower | Contributions slightly too high |
| The job lasts all twelve months of the year | Tax too high in a year with fewer months |
| The limit for other contributions (1,900 EUR) applies per person | Tax too high for some couples |
| Fixed amounts in the law (102, 1,230, 36, 175 and 1,900 EUR) scale with `index` | Tax too low if the law is not changed |
| Extra rise of the health ceiling in 2027 is not included | Contributions too low above today's ceiling |

## Requirements

- **INC-01** The income tax follows the tariff of § 32a EStG in all five zones, matches the
  official calculator after rounding, and is zero up to the basic allowance.
- **INC-02** A married couple pays twice the tax on half of its joint income.
- **INC-03** The solidarity surcharge is zero up to the exemption limit, rises by 11.9% of
  the tax above it and never exceeds 5.5% of the tax. Couples have twice the limit.
- **INC-04** Church tax is added at the configured rate.
- **INC-05** The tax saving of a deduction and the marginal rate are differences of the
  real tariff, including the surcharge.
- **INC-06** The tax-free amount of a state pension follows the law's table by start year
  and stays the same in euros when the pension rises.
- **INC-07** Payouts are taxed in full as far as they come from untaxed contributions, and
  with the Ertragsanteil by start age for the rest.
- **INC-08** The lump sums for employees, for pensions and for special expenses are deducted
  once per person. The first two never exceed the income they belong to.
- **INC-09** Pension, health and care contributions lower the taxable income. Unemployment
  insurance counts only below the cap.
- **INC-10** An employee pays half of every rate up to the ceilings, plus the whole
  childless surcharge. Without pension insurance there are no pension and unemployment
  contributions.
- **INC-11** A mini-job costs the employee only the own pension share, on at least 175 EUR,
  and no tax.
- **INC-12** In the transition range the contributions follow the reduced bases of
  § 20 Abs. 2a SGB IV.
- **INC-13** A pensioner pays half the health rate and the whole care rate on the state
  pension.
- **INC-14** VBL and bAV pensions are free of contributions up to the limit. Above it they
  pay the full health rate on the part above the allowance and the care rate on the whole
  amount. All pensions share one ceiling.
- **INC-15** Net pay is gross pay less contributions and the additional tax caused by the
  job. Net to gross returns the smallest gross pay that leaves at least the wanted net.
- **INC-16** `index` scales every euro limit, so rates do not change when income grows by
  the same factor.

## Out of scope

Use in the forecast and the web app, child allowances, private health insurance, voluntary
members of the statutory insurance, and health contributions on bAV lump sums, which
§ 229 SGB V spreads over 120 months.

## Sources

[docs/sources/income-tax.md](../sources/income-tax.md)
