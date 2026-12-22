# When can I retire?

## Purpose

Two answers above the chart: the earliest retirement age, and the highest withdrawal at
the entered retirement age, at which the plan never borrows for living costs.

## Inputs and defaults

None of its own. The search uses the inputs of the page and never changes them.

## Rules

### What works

A plan **works** if it never borrows for living costs until the end age: in every
retirement month, the income and the withdrawable assets cover the need of that month: the
withdrawal, the income tax and the insurance ([income-tax.md](income-tax.md#use-in-the-forecast)) (`forecast.borrows_for_living_costs`).

- **Borrowing counts, not the total.** Borrowed living costs count even if the debt is
  repaid or capped later ([debt.md](debt.md#rules)).
- **Other debt does not count by itself.** A purchase or a loan payment
  ([investments.md](investments.md#rules)) can cause debt and a negative total while the
  pensions still pay the living costs. It counts from the moment it leaves too little for
  them, because the money was spent or repays the debt.
- **Protected money is not available:** a Notgroschen (up to its buffer amount), and the
  balance of a bAV or an Altersvorsorgedepot, before and during its payout. Only the
  payout counts: a monthly one as income of its month, one at once through the ETF or Cash
  that receives it ([withdrawals.md](withdrawals.md#one-time-payments)).
- **Rounding.** Less than one cent over the whole plan does not count.

Even a withdrawal of 0 can fail, because somebody without income still pays for health
insurance.

### Earliest retirement age

The first whole year of age that works with the entered withdrawal, from the current age
to the end age. All ages are tried in this order, so no earlier one works.

- The current age means "right away". This is also the answer for someone who has
  already retired and whose plan works.
- Contributions run until the tested age, or longer for a depot that keeps paying after an
  early retirement ([altersvorsorgedepot.md](altersvorsorgedepot.md)). For a bAV
  they end at its payout start if that is earlier ([bav.md](bav.md#rules)). All other inputs
  stay as entered, also the start ages of pensions, payouts and part-time income. The
  early-retirement penalty of the state pension depends on its own start age.
- Retiring at the end age means one month of living costs. If even that does not work,
  the answer is "no age up to the end age".
- **A later age can fail again.** Example without growth: 5,000 EUR in an ETF that gets
  100 EUR a month, a withdrawal of 100 EUR, and 5,000 EUR a month into a Notgroschen that
  is still below its buffer amount. Retiring at 60 works until 64, because the ETF cannot
  cover a refill of 5,000 EUR. One more year of work makes the ETF large enough for one
  refill, and the rest is too little to live on. The page shows the
  earliest age and names the first later age that fails (entered rates only).

### Highest withdrawal

The highest monthly withdrawal, net and in today's money, that works at the entered retirement age,
in steps of 10 (`WITHDRAWAL_STEP`). It is rounded down, so the shown amount itself has
been tried and works. The entered withdrawal has no influence.

- **0 means less than one step**, also if not even 0 works. The page then says "less than 10
  EUR".
- **No upper limit.** The search stops at 1,000,000,000 (`WITHDRAWAL_LIMIT`), and the page
  says "or more".
- **A higher amount can work where a lower one fails**, because it leaves too little
  in the ETFs for a refill of a Notgroschen, which is then skipped. The
  search first finds the highest amount for the same plan without refills by
  bisection. Except in the next case, that plan always has at least as much money for living
  costs, so no higher amount can work. From there, every step of the real plan is tried
  downwards.
- **A refill can also raise the answer.** If a Notgroschen earns more
  than the ETFs, its growth above the amount pays for living costs. A refill can also sell
  ETF shares within a tax allowance that stays unused while Cash pays, and a shrinking
  buffer amount frees that money later. The plan without
  refills is then no upper bound. So if a refill is possible, the real plan is bisected too,
  and the downward search starts from the higher of the two results. In theory a still
  higher amount might exist, but the shown amount itself works.
- **Assumption.** The bisection assumes that, without refills, spending more never
  leaves more money later. Cash before ETF does not change this: spending one euro more can
  only use up Cash and sell ETF shares earlier. That can use a tax allowance that would stay
  unused while Cash pays, and move gains to a year in which they cost a voluntary member no
  contributions. Both save less than the euro that was spent. The tax on interest does not
  change it either, because it is always less than the interest itself.
- **Known exception.** The assumption can fail with several ETFs, or with several Cash
  assets and no ETF, that earn different rates. Income is credited by balance weight, and in
  equal parts if all are empty. Example without inflation, tax and insurance: 3,000 EUR in an
  ETF without growth, an empty ETF that earns 30%, a job of 1,000 EUR a month from 60 to 65
  and of 500 EUR until 70, a purchase of 4,000 EUR at 61 and an inheritance of 10,000 EUR at
  62. Up to 910 EUR a month, a small rest stays in the first ETF, which then gets the whole
  inheritance. From 920 EUR on both ETFs are empty after the purchase, and half of it goes to
  the better one. So 820 to 910 EUR fail and 920 EUR works, but the page shows 810 EUR. The
  shown amount itself always works. Trying every amount would find the higher one, but takes
  hundreds of forecasts for a case that needs an ETF to run empty at the right moment.

### Scenario

If there is a scenario (`uncertainty.scenario_inputs`,
[uncertainty.md](uncertainty.md#calculation)), both searches also run with the scenario
values, except that of the value being searched. The page then shows each answer as
"entered / scenario (difference)", for example `50 / 53 (+3)` or `2,450 EUR / 2,980 EUR
(+530 EUR)`. The first value uses the entered values, the second the scenario. The
difference is left out where one of the two values is not a number: "no age up to the
end age", "less than 10 EUR" and "or more". "Right away" is still an age and keeps its
difference. The first later age that fails is named for the entered values only.

### Display in the web app

The answers stand between the summary line and the chart, side by side or stacked when
narrow, with a help icon that explains the rule and its limits.

- **The chart comes first.** The search (`retirement.search_answers`) is a generator that
  pauses after every forecast. The page runs it as a background task on the event loop,
  0.3 seconds after the chart, and lets other events pass at each pause. Until it is done,
  the page says "Calculating ...".
- **Only current answers are shown.** Every new forecast first stops the running search
  and removes the answers. With invalid inputs, or if the search itself fails, the page
  says "Not available for these inputs". Unchanged inputs, for example after a switch to
  the log scale, get the known answers back without a new search.

The answers are not saved and not part of the CSV export or the CLI.

## Decisions

- **The rule is about borrowing for living costs, not about the total.** A total above
  zero can hide months of borrowing, and a total below zero can come from a purchase.
- **Rejected: bisection over the ages.** It misses the earliest age when a later one
  fails.
- **Rejected: a button.** The answers would be missing until someone looks for them.
- **Rejected: a worst and a best case.** Replaced by one scenario
  ([uncertainty.md](uncertainty.md#decisions)); the entered answer and the scenario
  answer are enough to see the effect of the sliders.
- **Rejected: a thread or a process for the search.** A thread competes for the same
  interpreter lock, and a process needs all inputs and is harder to stop. The cost is
  that one search step can delay another event.

## Requirements

- **RET-01** The app shows the earliest whole-year retirement age, from the current age to
  the end age, at which the entered net withdrawal, the tax and the insurance never need borrowing. It
  says so if there is none.
- **RET-02** The app shows the highest monthly withdrawal in today's money that never
  needs borrowing for living costs at the entered retirement age
  ([assumption](#highest-withdrawal)). It is rounded down to a multiple of 10 and the
  shown amount itself works. An amount below 10 and one without an upper limit are named
  as such.
- **RET-03** Borrowing for living costs counts even if it is repaid later. Debt from a
  purchase or a loan payment counts only once it leaves too little for living costs.
- **RET-04** Both answers are right for plans in which a later age or a higher withdrawal
  works differently from its neighbours: no earlier age works, and the first later age that
  fails is named. They match trying every value in random plans. The
  [known exception](#highest-withdrawal) can hide a higher withdrawal.
- **RET-06** The search changes no input. It works for people who have already retired,
  for start months within a year and for an end age right after the current age.
- **RET-07** The page shows the answers, their scenario values and the rule above the
  chart, in English and German, also at 390px.
- **RET-08** The chart is updated before the search starts. An edit stops the running
  search, and the page never shows answers for other inputs than the current ones, also not
  after an input error.
- **RET-09** With a scenario, both answers are also found with the scenario values and
  shown as "entered / scenario (difference)", the scenario part faded and marked as
  such. There is no difference where a value is not a number, and the first later age
  that fails is named for the entered values only. Without a scenario, only the entered
  answers are shown.

## Out of scope

- Probabilities, and the order of good and bad years. All rates are fixed.
- Finding a different saving rate, pension start age or asset mix.

## Sources

None. The rule is a choice of this app and uses no tax figures of its own.
