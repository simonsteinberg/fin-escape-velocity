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
from finev.uncertainty import ForecastInputs, bounded_cases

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
        normal: The age with the normal rates; ``None`` if no age works.
        worst: The latest age of all cases; ``None`` if a case has none.
        best: The earliest age of all cases; ``None`` if no case has one.
        fails_again_at: The first age after ``normal`` that would need
            borrowing again, if there is one.
    """

    normal: int | None
    worst: int | None
    best: int | None
    fails_again_at: int | None


@dataclass(frozen=True)
class HighestWithdrawal:
    """The highest monthly withdrawal without borrowing, in today's money.

    Zero means that not even one step can be paid.

    Attributes:
        normal: The withdrawal with the normal rates.
        worst: The lowest withdrawal of all cases.
        best: The highest withdrawal of all cases.
    """

    normal: int
    worst: int
    best: int


@dataclass(frozen=True)
class RetirementAnswers:
    """Both answers for one set of inputs.

    Attributes:
        age: The earliest retirement age.
        withdrawal: The highest withdrawal at the entered retirement age.
        has_range: Whether a bound moves a rate, so that there is a worst and
            a best case to show.
    """

    age: EarliestAge
    withdrawal: HighestWithdrawal
    has_range: bool


def search_answers(
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None = None,
) -> _Search[RetirementAnswers]:
    """Find both answers, one forecast at a time.

    The search takes many forecasts. It pauses after each of them, so that the
    caller can do other work in between or drop the search.

    Args:
        profile: User profile, with optional inflation bounds.
        assets: Asset definitions, with optional gain bounds.
        withdrawal: Withdrawal plan, with optional pension adjustment bounds.

    Yields:
        Nothing; every ``yield`` is a pause.

    Returns:
        The answers (the value of the ``StopIteration``).

    Raises:
        ValueError: If inputs are invalid.
        OverflowError: If an input is so large that a result is not finite.
    """
    cases = bounded_cases(profile, assets, withdrawal)
    ages = []
    withdrawals = []
    for case in cases:
        ages.append((yield from _earliest_age(case)))
        withdrawals.append((yield from _highest_withdrawal(case)))
    fails_again_at = yield from _next_failing_age(cases[0], ages[0])
    found = [age for age in ages if age is not None]
    return RetirementAnswers(
        age=EarliestAge(
            normal=ages[0],
            worst=max(found) if len(found) == len(ages) else None,
            best=min(found, default=None),
            fails_again_at=fails_again_at,
        ),
        withdrawal=HighestWithdrawal(
            normal=withdrawals[0],
            worst=min(withdrawals),
            best=max(withdrawals),
        ),
        has_range=len(cases) > 1,
    )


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


def _works_with(case: ForecastInputs, steps: int) -> _Search[bool]:
    """Check one withdrawal, given in steps, at the entered age."""
    profile, assets, withdrawal = case
    works = not borrows_for_living_costs(
        profile,
        assets,
        replace(withdrawal, monthly_withdrawal=float(steps * WITHDRAWAL_STEP)),
    )
    yield
    return works


def _highest_withdrawal(case: ForecastInputs) -> _Search[int]:
    """Return the highest withdrawal that works.

    A higher withdrawal can work where a lower one fails: it leaves too little
    for a top-up of a Notgroschen, which is then skipped. A plain bisection
    could therefore stop too low.

    Without the top-ups there is more money for living costs, so that plan
    can pay at least as much. Its highest withdrawal is found by bisection.
    From there, the search tries every step of the real plan downwards.
    """
    profile, assets, withdrawal = case
    without_top_ups = (
        profile,
        [replace(asset, notgroschen_keep_inflation=False) for asset in assets],
        withdrawal,
    )
    limit = WITHDRAWAL_LIMIT // WITHDRAWAL_STEP
    # Zero always works: without living costs nothing is borrowed for them.
    works, fails = 0, 1
    while fails <= limit and (yield from _works_with(without_top_ups, fails)):
        works, fails = fails, min(fails * 2, limit + 1)
    while fails - works > 1:
        middle = (works + fails) // 2
        if (yield from _works_with(without_top_ups, middle)):
            works = middle
        else:
            fails = middle
    while works > 0 and not (yield from _works_with(case, works)):
        works -= 1
    return works * WITHDRAWAL_STEP
