"""Scenario of the total, from one slider per number input.

Each slider picks a scenario value of its input. The scenario reruns the
deterministic forecast with all scenario values at once. It is a
what-if within the user's own settings, not a probability statement.
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from finev.forecast import forecast_wealth, price_levels
from finev.models import (
    Asset,
    UserProfile,
    WithdrawalPlan,
    entered,
    with_scenario,
)

#: Arguments of one forecast run.
ForecastInputs = tuple[UserProfile, list[Asset], WithdrawalPlan]


def without_scenario(
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None = None,
) -> ForecastInputs:
    """Return the forecast inputs with the entered values only.

    Args:
        profile: User profile, with its scenario values.
        assets: Asset definitions, with their scenario values.
        withdrawal: Withdrawal plan, with its scenario values and those of
            the state pension.

    Returns:
        The inputs without any scenario value.
    """
    return (
        entered(profile),
        [entered(asset) for asset in assets],
        entered(withdrawal or WithdrawalPlan()),
    )


def scenario_inputs(
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None = None,
) -> ForecastInputs | None:
    """Return the forecast inputs of the scenario, without scenario values.

    The scenario values of an inactive asset play no part.

    Args:
        profile: User profile, with its scenario values.
        assets: Asset definitions, with their scenario values.
        withdrawal: Withdrawal plan, with its scenario values and those of
            the state pension.

    Returns:
        The inputs with every scenario value in place of its entered value,
        or ``None`` when no scenario value differs from its entered value.
    """
    asset_list = list(assets)
    plain = without_scenario(profile, asset_list, withdrawal)
    scenario: ForecastInputs = (
        with_scenario(profile),
        [
            with_scenario(asset) if asset.active else entered(asset)
            for asset in asset_list
        ],
        with_scenario(withdrawal or WithdrawalPlan()),
    )
    if scenario == plain:
        return None
    return scenario


def scenario_total(
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None = None,
) -> pd.Series | None:
    """Return the total of the scenario for every month.

    Args:
        profile: User profile, with its scenario values.
        assets: Asset definitions, with their scenario values.
        withdrawal: Withdrawal plan, with its scenario values and those of
            the state pension.

    Returns:
        The ``total`` column of the scenario run, with the index of the
        forecast, or ``None`` when no scenario value differs from its
        entered value.
    """
    inputs = scenario_inputs(profile, assets, withdrawal)
    if inputs is None:
        return None
    return forecast_wealth(*inputs)["total"]


def scenario_price_levels(
    profile: UserProfile, month_index: pd.Series
) -> pd.Series:
    """Return the price levels of the scenario.

    Args:
        profile: User profile, with its scenario values.
        month_index: Months since the forecast start.

    Returns:
        The :func:`~finev.forecast.price_levels` at the scenario inflation
        rate, which is the entered one when the slider does not change it.
    """
    return price_levels(with_scenario(profile), month_index)
