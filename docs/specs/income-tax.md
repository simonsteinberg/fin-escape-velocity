# Income tax and social contributions

## Purpose

German income tax, solidarity surcharge and social contributions: the calculators, and how
the forecast uses them for the income of every year. Nobody enters a tax rate.

## Inputs and defaults

All values are the law of 2026 and live in [`config.json`](../../src/finev/config.json):
`EST_*` for the income tax and `SV_*` for the contributions. The surcharge rate and the
church tax rate are the existing `ETF_SOLIDARITAETSZUSCHLAG` (5.5%) and `ETF_KIRCHENSTEUER`
(0%). Excerpts of the law are in [docs/sources/income-tax.md](../sources/income-tax.md).

| Input | Meaning | Default |
|---|---|---|
| `status` | Filing as single or married (joint assessment) | single |
| `childless` | Pays the childless surcharge of care insurance | no |
| `pension_insured` | The job pays into the pension insurance. Off means a pensioner with a full old-age pension after the regular retirement age. | yes |
| `relief_year` | Calendar year after the 64th birthday, for the relief for older people | none (no relief) |
| `index` | Factor on all euro limits | 1 |

The forecast takes them from the profile ([forecast.md](forecast.md#inputs-and-defaults)):

| Field of the profile | Meaning | Default |
|---|---|---|
| `filing_status` | Single, or married with joint assessment | single |
| `partner_income` | Yearly taxable income of the partner in today's money. It rises with inflation. Only used for a couple. | 0 EUR |
| `childless` (web app: "I have children", the opposite) | Childless surcharge of care insurance | no |
| `start_year` | Calendar year in which the forecast starts. The web app and the CLI pass the current year. | 2026 |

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
− relief for people above 64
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
apply to the state pension, to VBLklassik, to Altersvorsorgedepot payouts and to a bAV as
Direktversicherung, Pensionskasse or Pensionsfonds, because they are income under § 22 EStG.

**Relief for people above 64** (Altersentlastungsbetrag, § 24a EStG). It is a percentage of
the gross wages and the fully taxed payouts, up to a maximum per person and year. The
calendar year after the 64th birthday (`relief_year`) fixes both for life: 12.8% and 608 EUR
for 2026, 7.2% and 342 EUR for 2040, nothing from 2058. The state pension, payouts taxed with
the Ertragsanteil and a mini-job do not count. The 102 EUR lower the pensions that do not
count first. Before `relief_year` there is no relief, so the caller passes none.

> Payouts of 5,000 EUR and no other income, `relief_year` 2026: 12.8% of 4,898 EUR are 627
> EUR, so the relief is the maximum of 608 EUR. At a taxable income of 30,000 EUR this saves
> 171 EUR of tax a year.

For a couple the relief is worked out for each partner. For the net pay of a job,
`relief_base` is the other income that already counts, and the job gets only what is left
below the maximum.

**VBLklassik.** The share from untaxed contributions differs from person to person. The VBL
states it when the pension starts. The forecast taxes the whole pension
([vblklassik.md](vblklassik.md#rules)). That gives too much tax for pensions that come
partly from taxed contributions.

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
with a full pension) there are no pension and unemployment contributions. These pensioners
have no claim to sick pay, so they pay the reduced health rate of 14.0% plus the additional
rate (8.45% as their half), and the health contribution is deductible without the 4% cut.

**Contributions of pensioners** with compulsory insurance (KVdR):

| Income | Health | Care |
|---|---|---|
| State pension | 8.75% | 3.6% |
| VBL and bAV together, up to 197.75 EUR a month | 0 | 0 |
| VBL and bAV together, above | 17.5% of the part above 197.75 EUR | 3.6% of the whole amount |
| Altersvorsorgedepot payouts | 0 | 0 |

Next to an insured job the wage uses up a ceiling before VBL and bAV, and the state pension
has a ceiling of its own (§ 230 SGB V). Without a job the state pension uses up the ceiling
first. How a pension is taxed makes no difference
for the contributions.

**Net to gross.** `gross_monthly_pay` returns the **smallest gross pay that leaves at least
the wanted net pay**. Net pay rises with gross pay, except at the mini-job limit, where tax
and all contributions start:

- If no gross pay leaves exactly the wanted net, it returns the next one that leaves more.
  Example: single without other income, 590 EUR net. A mini-job leaves at most 581.29 EUR
  and 603.01 EUR gross leave 603.01 EUR, so the result is 603.01 EUR.
- If a mini-job and a regular job leave the same net, which happens with other income, it
  returns the mini-job.

**Index.** All limits, allowances and tariff zones scale with `index`, also the maximum of
the relief for people above 64. If income grows by
the same factor, the tax and contribution rates stay the same. The taxable share of the
state pension does not depend on it and follows the start year.

### Use in the forecast

**Tax year.** A tax year is a year of age, from N years 0 months to N years 11 months, as in
[cashflow.md](cashflow.md#years). Pensions, payouts, jobs and retirement all start on a
birthday or in the first month of the forecast, so all income of a tax year is known when it
begins. `forecast._plan_tax_year` fixes it once a year, and `tax_year.year_charges` returns
the tax and the contributions of each month.

**Tax of the year.** All taxable income of the year goes through the calculators above:
state pension, VBL, bAV and depot payouts, wages above the mini-job limit and the partner's
income. The tax is **withheld in proportion to the taxed income of each month**, so every
month has the same rate, the months add up to the tax of the year exactly, and no month
owes more than it receives.

**Tax on a one-time payout** (a bAV at once, the one-time payment of a depot). It bears the
additional income tax that it causes:

1. The tax of the year is calculated without the payout as taxed income. The contributions
   stay the same, also the 1/120 a month that the payout adds from the next month on. This
   tax is withheld from the regular income as above.
2. The tax of the year with the payout, less that tax, is set aside from the payout in the
   month it arrives.
3. Several payouts in one tax year share it in proportion to their taxable parts, each in its
   own month.

So the payout does not change the tax on the regular income of its year, except through the
contributions that become deductible. Regular tax and set-aside tax together are the tax of
the year. An inheritance has only its own inheritance tax.

**Before retirement** the user lives on the salary (`annual_income` of the state pension
tile, raised by the salary increase), which is not part of the forecast. Pensions, payouts
and part-time income come on top. They bear the *additional* tax: the tax with them less the
tax on the salary alone. The same holds for the contributions. The retirement falls on a
birthday, so a tax year is worked as a whole or not at all. A salary up to the mini-job
limit counts as none. The additional tax is negative if the contributions save more tax on
the salary than the income costs, for example in the years after a one-time payment, when
only its 1/120 a month counts for the contributions.

**Couples.** The plan bears the tax of the couple less the tax that the partner's income
alone would cost in joint assessment. So the user gets the whole advantage of the joint
tariff that is left next to that income. If the contributions of the user lower the tax on
the partner's income, the tax is negative, never below minus the contributions. The
contributions and the living costs of the partner are not part of the plan.

**Calendar years** decide about the taxable share of the state pension and the relief for
people above 64. The year of an age is the start year plus the full years since the forecast
start. The month of the start is not an input, so the year can be one too early. That makes
the taxable share up to half a point too low and the relief slightly too high.

- The tax-free amount comes from the first twelve months of the pension and stays the same
  in euros. For a pension that already runs, these months are calculated back with its yearly
  adjustment.
- The relief starts with the year of age 65.

**Limits and inflation.** All euro limits rise with the average inflation rate. The
contributions use the price level of the month, the tax the mean price level of the year. So
an income that keeps its real value has the same rate every year. A nominal pension like
VBLklassik loses real value and is taxed less over time.

**Health and care insurance** is always the statutory one. Which rule applies depends on the
month:

| Situation | Contributions |
|---|---|
| Before retirement | Only the additional ones, on top of those on the salary. Without a salary, only those on pensions and jobs. |
| In retirement with a state pension or an insured job | Compulsory: the tables above. Capital gains, interest and depot payouts are free. |
| In retirement with neither (usually before the state pension starts) | **Voluntary member**, see below |
| Mini-job | The employee's pension share only. Several mini-jobs up to the limit together stay mini-jobs, above it all of them are insured jobs. |

A job is free of pension and unemployment contributions from age 67 on if a state pension is
drawn.

**Voluntary members** pay the whole contribution on all income up to the ceiling, at least on
1,318.33 EUR a month. At today's values the minimum is 270.26 EUR a month (16.9% health and
3.6% care), which is also what somebody pays who lives on savings only. It comes from the
assets.

- VBL and bAV count at 17.5% without the allowance, everything else at 16.9%.
- **Gains from ETF sales** count with their taxable part (70%) and **interest on Cash** in
  full, together less 51 EUR a year. The saver's allowance does not matter here. What
  counts is one twelfth of the sum of the tax year **before**, as the health funds do with
  the last tax assessment. This also solves the circle that the contributions are paid by
  selling ETF shares, which causes gains.
- Depot payouts count. A mini-job counts for care insurance only.

**One-time payments** (a bAV at once, the one-time payment of a depot) do not count in their
own month. Each of the following 120 months counts 1/120 of them. For a pensioner the
allowance and the limit apply to the sum with the other occupational pensions. Depot
payments count for voluntary members only. If the payment falls before retirement, these
contributions come out of the other income or the assets of the plan.

> Single, 67 in 2026, childless, state pension of 1,500 EUR a month, no inflation. Tax-free
> are 16% of 18,000 EUR, 2,880 EUR. Contributions: 12.95% of 18,000 EUR, 2,331 EUR, all
> deductible. Taxable: 18,000 less 2,880, 102, 36 and 2,331, which is 12,651 EUR. The tax
> is 43 EUR a year. Left are 1,302 EUR a month.

### Simplifications

The last column says in which direction the result is wrong. "Too high" for a tax or a
contribution means that the forecast is too low.

| Simplification | Effect |
|---|---|
| Taxable income and tax are not rounded down to whole euros | Tax too high by less than 2 EUR a year (couples 4 EUR) |
| A bAV as Direktzusage or Unterstützungskasse is treated like the others, though it is wage income with a Versorgungsfreibetrag | Tax too high. For a start in 2026 the allowance is up to 960 + 288 EUR, about 306 EUR of tax a year at a taxable income of 20,000 EUR. |
| Church tax is not deducted as a special expense | Tax too high if a church tax rate is set |
| No child discount in care insurance (0.25 points for the 2nd to 5th child under 25) | Contributions too high for these parents |
| Higher employee share of care insurance in Saxony ignored | Contributions too low there |
| Average additional health rate instead of the rate of the user's fund | Either way |
| No private health insurance, and every pensioner is assumed to be in the compulsory insurance of pensioners | Wrong for private insurance. Contributions too low for pensioners who are voluntary members and also pay on other income. |
| No free family insurance through a partner | Contributions too high for a partner without much own income |
| Before retirement, everybody is insured through the salary, also if none is entered | Too low for somebody who lives on savings before the retirement age |
| A full old-age pension before the regular retirement age, with a job, is not a case of its own | Health contribution too high by 0.3% of the wage, because there is no claim to sick pay either |
| The first and the last tax year can have fewer months. Only these months count as income, but all yearly amounts apply. | Tax too low in such a year |
| Gains from ETF sales and interest keep the flat tax. There is no check whether the tariff would be lower (Günstigerprüfung), and the relief for people above 64 does not count them. | Tax too high for people with little other income |
| One saver's allowance of 1,000 EUR, also for a couple | Tax too high for a couple |
| The voluntary member's gains and interest are those of the year before, and none in the first year of the forecast | Contributions late by a year, and too low if the plan ends or the state pension starts right after a year with high gains or interest |
| Increases of the state pension from more working years after its start count as taxed in full | Tax slightly too high |
| The pension contributions of a mini-job are not deducted from the taxable income | Tax slightly too high |
| Several mini-jobs next to a regular job stay free, while the law frees only one | Contributions and tax too low |
| Income tax is withheld in the month of the income; the tax office may ask for it later | Slightly too low wealth |
| Limits grow with prices, but by law they mostly follow wages | Tax and contributions too high if wages grow faster |
| The limit for other contributions (1,900 EUR) applies per person, while the law compares the sums of both partners | Either way: up to about 125 EUR a year too low and 100 EUR too high. Too low if only one partner stays below the limit and the other is far above it, too high if the room one partner leaves would cover the other. |
| Fixed amounts in the law (102, 1,230, 36, 175 and 1,900 EUR, and the maximum of the relief above 64) scale with `index` | Tax too low if the law is not changed |
| Extra rise of the health ceiling in 2027 is not included | Contributions too low above today's ceiling |

## Decisions

- **Rejected: a library.** The rules are short and the tax values stay in
  `config.json`, which needs an update each year.
- **Rejected: rounding to whole euros.** Small changes keep small effects, and net to
  gross has an exact answer.
- **Rejected: separate index factors for tax and social insurance**, because the
  forecast has only one inflation rate.
- **Rejected: an error for net pay without a gross pay** (net pay jumps at the mini-job
  limit), because the user cannot know these gaps.
- **A mini-job counts with pension contributions**, the rule without an opt-out.
- **The taxed share of a VBL pension is an argument**, because it depends on each
  person's contributions.
- **Payouts taxed with the Ertragsanteil are a field of their own**, because they get
  no relief for older people. The caller must split a VBL pension.
- **A year of age is the tax year.** Rejected: calendar years, because they need the month
  of birth and cut every year of the chart in two.
- **Tax in proportion to the income of the month.** Rejected: one payment at the end of the
  year, because the plan may have spent the money by then. Rejected: twelve equal parts,
  because a year with a payout in its last month would need money it does not have yet.
- **A one-time payout bears its additional tax.** Rejected: one rate for the whole income of
  the year, because the payout would then raise the tax on the pension, and the monthly
  numbers of that year would match no other year. The tax of the year is the same either way.
- **The whole year is planned at its start.** Rejected: an estimate that is corrected in the
  last month, because all income is known.
- **Limits follow the average inflation rate**, because it is the only general rate of the
  forecast. Without it, inflation alone would raise the tax rate every year.
- **The user gets the whole advantage of the joint tariff.** Rejected: a split by income,
  because the partner's income is only an input for the tax.
- **Capital gains and interest of the year before.** Rejected: solving them and the
  contributions of the same year together. The health funds use the last tax assessment, too.
- **"I have children" is on by default**, because most people have children. Rejected: the
  number of children of an Altersvorsorgedepot, which counts only those with Kindergeld.
- **No tax inputs any more.** Rejected: an optional rate that replaces the calculation,
  because two sources for one number are hard to explain.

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
  childless surcharge. A pensioner with a full old-age pension pays no pension and
  unemployment contributions and the reduced health rate, which is deductible in full.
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
  job. Net to gross returns the smallest gross pay that leaves at least the wanted net, also
  for huge amounts. Amounts that are not finite and an `index` of 0 or less raise an error.
- **INC-16** `index` scales every euro limit, so rates do not change when income grows by
  the same factor.
- **INC-17** People above 64 get the relief of § 24a EStG on gross wages and fully taxed
  payouts, with the percentage and maximum of the year after their 64th birthday. The state
  pension and payouts taxed with the Ertragsanteil do not count. Without that year there is
  no relief.
- **INC-18** The forecast calculates the tax of each year of age from all taxable income of
  that year. The tax withheld in its months adds up to the tax of the year exactly, also when
  a pension, a payout or a job starts or ends in that year and in a short first or last
  year. No month owes more tax than its taxed income. A one-time payout bears the additional
  tax that it causes in the month it arrives, several share it by their taxable parts, and the
  other tax of the year is that without the payout as income.
- **INC-19** The taxable share of the state pension and the relief for people above 64 follow
  the calendar years that the start year gives. The tax-free amount of the pension stays the
  same in euros. The web app and the CLI use the current year.
- **INC-20** Before retirement, pensions, payouts and part-time income bear only the
  additional tax and contributions on top of the salary. From the retirement age on no
  salary counts.
- **INC-21** For a couple, the plan bears the joint tax less the tax on the partner's income
  alone. The partner's income rises with inflation and has no effect for a single person.
- **INC-22** In retirement, contributions are due on the state pension, on VBL and bAV with
  the allowance, and on jobs. Next to an insured job the wage uses up the ceiling before VBL
  and bAV, and the state pension has its own. Childless people pay the surcharge.
- **INC-23** Somebody in retirement without a state pension and without an insured job pays
  as a voluntary member: at least on the minimum base, on VBL and bAV at the general rate
  without an allowance, on depot payouts, and on the ETF gains and the
  interest of the year before.
- **INC-24** A one-time payment counts with 1/120 in each of the 120 months after it, and not
  in its own month.
- **INC-25** The limits rise with the average inflation rate. Income that keeps its real
  value has the same tax and contribution rate every year.
- **INC-26** Without taxable income and without contributions, a forecast is the same as one
  without this calculation.

## Out of scope

Child allowances, private health insurance, family insurance, the contributions and pensions
of the partner, and the Günstigerprüfung for capital gains.

## Sources

[docs/sources/income-tax.md](../sources/income-tax.md)
