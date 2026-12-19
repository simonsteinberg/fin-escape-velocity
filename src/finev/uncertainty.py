"""Worst and best case for the total, from the bounds on the input rates.

The range is not a probability statement. It reruns the deterministic forecast
with every bounded rate at its unfavourable and at its favourable end at once.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from enum import Enum

import pandas as pd

from finev.forecast import forecast_wealth
from finev.models import (
    NON_BALANCE_ASSET_TYPES,
    Asset,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)


class _Case(Enum):
    """Which end of the bounds a forecast run uses."""

    NORMAL = "normal"
    UNFAVOURABLE = "unfavourable"
    FAVOURABLE = "favourable"


_Inputs = tuple[UserProfile, list[Asset], WithdrawalPlan]


def _pick(
    case: _Case,
    normal: float | None,
    unfavourable: float | None,
    favourable: float | None,
) -> float | None:
    """Return the rate for a case; a missing bound keeps the normal rate."""
    bound = {
        _Case.NORMAL: None,
        _Case.UNFAVOURABLE: unfavourable,
        _Case.FAVOURABLE: favourable,
    }[case]
    return normal if bound is None else bound


def _asset_for(asset: Asset, case: _Case) -> Asset:
    """Return the asset at one end of its bounds, without the bounds."""
    has_effect = (
        asset.active and asset.asset_type not in NON_BALANCE_ASSET_TYPES
    )
    return replace(
        asset,
        annual_gain_rate=_pick(
            case if has_effect else _Case.NORMAL,
            asset.annual_gain_rate,
            asset.annual_gain_rate_lower,
            asset.annual_gain_rate_upper,
        ),
        annual_gain_rate_lower=None,
        annual_gain_rate_upper=None,
    )


def _pension_for(pension: StatePension, case: _Case) -> StatePension:
    """Return the state pension at one end of its bounds."""
    rate = _pick(
        case,
        pension.adjustment_rate,
        pension.adjustment_rate_lower,
        pension.adjustment_rate_upper,
    )
    assert rate is not None
    return replace(
        pension,
        adjustment_rate=rate,
        adjustment_rate_lower=None,
        adjustment_rate_upper=None,
    )


def _profile_for(profile: UserProfile, case: _Case) -> UserProfile:
    """Return the profile at one end of its inflation bounds.

    High inflation is the unfavourable end, because withdrawals follow it.
    """
    rate = _pick(
        case,
        profile.average_inflation_rate,
        profile.average_inflation_rate_upper,
        profile.average_inflation_rate_lower,
    )
    assert rate is not None
    return replace(
        profile,
        average_inflation_rate=rate,
        average_inflation_rate_lower=None,
        average_inflation_rate_upper=None,
    )


def _inputs_for(inputs: _Inputs, case: _Case) -> _Inputs:
    """Return the forecast inputs of a case."""
    profile, assets, withdrawal = inputs
    pension = withdrawal.state_pension
    if pension is not None:
        withdrawal = replace(
            withdrawal, state_pension=_pension_for(pension, case)
        )
    return (
        _profile_for(profile, case),
        [_asset_for(asset, case) for asset in assets],
        withdrawal,
    )


def total_range(
    base: pd.DataFrame,
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None = None,
) -> pd.DataFrame | None:
    """Return the worst and best case of the total for every month.

    Each edge is the lowest or highest total of three runs: the base forecast
    and the two cases. Taking the extremes matters where a better rate lowers
    the total: an inheritance is split across the ETFs by balance, so a better
    rate for a weak ETF draws money away from a stronger one. The range must
    contain the base forecast in such a case, too.

    Args:
        base: Result of ``forecast_wealth`` for the same inputs.
        profile: User profile, with optional inflation bounds.
        assets: Asset definitions, with optional gain bounds.
        withdrawal: Withdrawal plan, with optional pension adjustment bounds.

    Returns:
        A frame with the columns ``lower`` and ``upper`` and the index of
        ``base``, or ``None`` when no bound moves a rate.
    """
    inputs = (profile, list(assets), withdrawal or WithdrawalPlan())
    normal = _inputs_for(inputs, _Case.NORMAL)
    totals = [base["total"]]
    for case in (_Case.UNFAVOURABLE, _Case.FAVOURABLE):
        case_inputs = _inputs_for(inputs, case)
        if case_inputs != normal:
            totals.append(forecast_wealth(*case_inputs)["total"])
    if len(totals) == 1:
        return None
    runs = pd.concat(totals, axis="columns")
    return pd.DataFrame(
        {
            "lower": runs.min(axis="columns"),
            "upper": runs.max(axis="columns"),
        }
    )
