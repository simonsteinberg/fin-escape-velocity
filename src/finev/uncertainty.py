"""Scenario of the total, from one slider per rate.

Every slider value ``s`` turns its rate into ``rate * (1 + s)``. The scenario
reruns the deterministic forecast with all scenario rates at once. It is a
what-if within the user's own settings, not a probability statement.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

import pandas as pd

from finev.forecast import forecast_wealth, scenario_rate
from finev.models import (
    NON_BALANCE_ASSET_TYPES,
    Asset,
    UserProfile,
    WithdrawalPlan,
)

#: Arguments of one forecast run.
ForecastInputs = tuple[UserProfile, list[Asset], WithdrawalPlan]


def _scenario_asset(asset: Asset) -> Asset:
    """Return the asset with its scenario gain rate and the slider at 0."""
    plain = replace(asset, annual_gain_rate_slider=0.0)
    if not asset.active or asset.asset_type in NON_BALANCE_ASSET_TYPES:
        return plain
    rate = asset.effective_annual_gain_rate()
    scenario = scenario_rate(rate, asset.annual_gain_rate_slider)
    if scenario == rate:
        return plain
    return replace(plain, annual_gain_rate=scenario)


def _without_sliders(inputs: ForecastInputs) -> ForecastInputs:
    """Return the inputs with every slider at 0 and the entered rates."""
    profile, assets, withdrawal = inputs
    pension = withdrawal.state_pension
    if pension is not None:
        withdrawal = replace(
            withdrawal,
            state_pension=replace(pension, adjustment_rate_slider=0.0),
        )
    return (
        replace(profile, average_inflation_rate_slider=0.0),
        [replace(asset, annual_gain_rate_slider=0.0) for asset in assets],
        withdrawal,
    )


def scenario_inputs(
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None = None,
) -> ForecastInputs | None:
    """Return the forecast inputs of the scenario, with every slider at 0.

    Args:
        profile: User profile, with the slider of the inflation rate.
        assets: Asset definitions, with the sliders of their gain rates.
        withdrawal: Withdrawal plan, with the slider of the pension
            adjustment.

    Returns:
        The inputs with every rate at ``rate * (1 + slider)``, or ``None``
        when no slider moves a rate.
    """
    asset_list = list(assets)
    withdrawal = withdrawal or WithdrawalPlan()
    pension = withdrawal.state_pension
    scenario_withdrawal = withdrawal
    if pension is not None:
        scenario_withdrawal = replace(
            withdrawal,
            state_pension=replace(
                pension,
                adjustment_rate=scenario_rate(
                    pension.adjustment_rate, pension.adjustment_rate_slider
                ),
                adjustment_rate_slider=0.0,
            ),
        )
    scenario: ForecastInputs = (
        replace(
            profile,
            average_inflation_rate=scenario_rate(
                profile.average_inflation_rate,
                profile.average_inflation_rate_slider,
            ),
            average_inflation_rate_slider=0.0,
        ),
        [_scenario_asset(asset) for asset in asset_list],
        scenario_withdrawal,
    )
    if scenario == _without_sliders((profile, asset_list, withdrawal)):
        return None
    return scenario


def scenario_total(
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None = None,
) -> pd.Series | None:
    """Return the total of the scenario for every month.

    Args:
        profile: User profile, with the slider of the inflation rate.
        assets: Asset definitions, with the sliders of their gain rates.
        withdrawal: Withdrawal plan, with the slider of the pension
            adjustment.

    Returns:
        The ``total`` column of the scenario run, with the index of the
        forecast, or ``None`` when no slider moves a rate.
    """
    inputs = scenario_inputs(profile, assets, withdrawal)
    if inputs is None:
        return None
    return forecast_wealth(*inputs)["total"]
