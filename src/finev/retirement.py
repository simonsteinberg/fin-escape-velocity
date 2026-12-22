"""Search for the earliest retirement age and the highest withdrawal.

Both answers follow one rule: the plan never borrows for living costs until
its end age (:func:`~finev.forecast.borrows_for_living_costs`). The engine
decides that for one plan at a time; this module only picks the plans to try.
"""

from __future__ import annotations

from collections.abc import Generator, Iterable
from dataclasses import dataclass, replace

from finev.forecast import borrows_for_living_costs
from finev.models import Asset, UserProfile, WithdrawalPlan
from finev.uncertainty import (
    ForecastInputs,
    scenario_inputs,
    without_scenario,
)

#: Withdrawals are tried, and therefore rounded down, in steps of this many
#: units of the currency.
WITHDRAWAL_STEP = 10

#: Highest withdrawal that is tried. It is only reached if the money hardly
#: has to last, for example with extreme deflation.
WITHDRAWAL_LIMIT = 1_000_000_000

#: A search that pauses (``yield``) after every forecast it runs.
type _Search[Result] = Generator[None, None, Result]


@dataclass(frozen=True)
class EarliestAge:
    """The earliest retirement age without borrowing for living costs.

    Attributes:
        entered: The age with the entered rates; ``None`` if no age works.
        scenario: The age with the scenario rates; ``None`` if no age works
            or if there is no scenario.
        fails_again_at: The first age after ``entered`` that would need
            borrowing again, if there is one.
    """

    entered: int | None
    scenario: int | None
    fails_again_at: int | None


@dataclass(frozen=True)
class HighestWithdrawal:
    """The highest monthly withdrawal without borrowing, in today's money.

    Zero means that not even one step can be paid.

    Attributes:
        entered: The withdrawal with the entered rates.
        scenario: The withdrawal with the scenario rates; ``None`` if there
            is no scenario.
    """

    entered: int
    scenario: int | None


@dataclass(frozen=True)
class RetirementAnswers:
    """Both answers for one set of inputs.

    Attributes:
        age: The earliest retirement age.
        withdrawal: The highest withdrawal at the entered retirement age.
        has_scenario: Whether a scenario value differs from its entered
            value, so that there are scenario answers to show.
    """

    age: EarliestAge
    withdrawal: HighestWithdrawal
    has_scenario: bool


def search_answers(
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None = None,
) -> _Search[RetirementAnswers]:
    """Find both answers, one forecast at a time.

    The search takes many forecasts. It pauses after each of them, so that the
    caller can do other work in between or drop the search.

    Args:
        profile: User profile, with its scenario values.
        assets: Asset definitions, with their scenario values.
        withdrawal: Withdrawal plan, with its scenario values and those of
            the state pension. The age search ignores the scenario value of
            the retirement age, the withdrawal search that of the monthly
            withdrawal.

    Yields:
        Nothing; every ``yield`` is a pause.

    Returns:
        The answers (the value of the ``StopIteration``).

    Raises:
        ValueError: If inputs are invalid.
        OverflowError: If an input is so large that a result is not finite.
    """
    asset_list = list(assets)
    plan = withdrawal or WithdrawalPlan()
    entered = without_scenario(profile, asset_list, plan)
    scenario = scenario_inputs(profile, asset_list, plan)
    age = yield from _earliest_age(entered)
    amount = yield from _highest_withdrawal(entered)
    fails_again_at = yield from _next_failing_age(entered, age)
    scenario_age: int | None = None
    scenario_amount: int | None = None
    if scenario is not None:
        # Each search keeps the scenario value of the value it searches out.
        age_case = scenario_inputs(
            _drop(profile, "retirement_age"), asset_list, plan
        )
        amount_case = scenario_inputs(
            profile, asset_list, _drop(plan, "monthly_withdrawal")
        )
        scenario_age = age
        if age_case is not None:
            scenario_age = yield from _earliest_age(age_case)
        scenario_amount = amount
        if amount_case is not None:
            scenario_amount = yield from _highest_withdrawal(amount_case)
    return RetirementAnswers(
        age=EarliestAge(
            entered=age,
            scenario=scenario_age,
            fails_again_at=fails_again_at,
        ),
        withdrawal=HighestWithdrawal(entered=amount, scenario=scenario_amount),
        has_scenario=scenario is not None,
    )


def _drop[T: (UserProfile, WithdrawalPlan)](item: T, name: str) -> T:
    """Return the item without the scenario value of one field."""
    if name not in item.scenario:
        return item
    rest = {key: v for key, v in item.scenario.items() if key != name}
    return replace(item, scenario=rest)


def _works_at_age(case: ForecastInputs, age: int) -> _Search[bool]:
    """Check one retirement age with the entered withdrawal."""
    profile, assets, withdrawal = case
    works = not borrows_for_living_costs(
        replace(profile, retirement_age=age), assets, withdrawal
    )
    yield
    return works


def _earliest_age(case: ForecastInputs) -> _Search[int | None]:
    """Return the first age that works, trying every age from today on.

    A later age can fail where an earlier one works, so a bisection could miss
    the first one. Ages before the current one all mean "retired today".
    """
    profile = case[0]
    for age in range(profile.current_age_years, profile.end_age + 1):
        if (yield from _works_at_age(case, age)):
            return age
    return None


def _next_failing_age(
    case: ForecastInputs, earliest: int | None
) -> _Search[int | None]:
    """Return the first age after the earliest one that does not work."""
    if earliest is None:
        return None
    for age in range(earliest + 1, case[0].end_age + 1):
        if not (yield from _works_at_age(case, age)):
            return age
    return None


def _works_with(
    case: ForecastInputs, steps: int, *, top_ups: bool = True
) -> _Search[bool]:
    """Check one withdrawal, given in steps, at the entered age."""
    profile, assets, withdrawal = case
    works = not borrows_for_living_costs(
        profile,
        assets,
        replace(withdrawal, monthly_withdrawal=float(steps * WITHDRAWAL_STEP)),
        top_up_notgroschen=top_ups,
    )
    yield
    return works


def _bisect_withdrawal(case: ForecastInputs, *, top_ups: bool) -> _Search[int]:
    """Return a withdrawal, in steps, that works while one step more fails.

    Zero means that not even one step works.
    """
    limit = WITHDRAWAL_LIMIT // WITHDRAWAL_STEP
    # Zero is never tried. Even it can fail, because insurance can be due
    # without any income, and then it still means less than one step.
    works, fails = 0, 1
    while fails <= limit and (
        yield from _works_with(case, fails, top_ups=top_ups)
    ):
        works, fails = fails, min(fails * 2, limit + 1)
    while fails - works > 1:
        middle = (works + fails) // 2
        if (yield from _works_with(case, middle, top_ups=top_ups)):
            works = middle
        else:
            fails = middle
    return works


def _highest_withdrawal(case: ForecastInputs) -> _Search[int]:
    """Return the highest withdrawal that works.

    Without refills of a Notgroschen, one bisection finds it. A refill breaks
    the order that a bisection needs, in two ways:

    A higher withdrawal can work where a lower one fails, because it leaves
    too little in the ETFs for a refill, which is then skipped. The plan
    without refills usually has more money for living costs, so its highest
    withdrawal is the upper bound.

    If the buffer earns more than the ETFs, its growth above the amount pays
    for living costs. A refill can also use an ETF tax allowance that stays
    unused while Cash pays. The refilled plan can then afford more than that
    bound.
    So the real plan is bisected too.

    From the higher result, every step of the real plan is tried downwards.
    """
    works = yield from _bisect_withdrawal(case, top_ups=False)
    if not any(
        a.notgroschen and a.notgroschen_target > 0 and a.monthly_contribution
        for a in case[1]
    ):
        return works * WITHDRAWAL_STEP
    with_refills = yield from _bisect_withdrawal(case, top_ups=True)
    works = max(works, with_refills)
    while works > 0 and not (yield from _works_with(case, works)):
        works -= 1
    return works * WITHDRAWAL_STEP
