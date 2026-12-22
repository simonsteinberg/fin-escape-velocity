"""Shared fixtures of the application tests."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

import pytest

from finev.config import FinevConfig, get_config


def config_without_charges() -> FinevConfig:
    """Return the configuration without income tax and contributions."""
    config = get_config()
    return replace(
        config,
        est=replace(config.est, grundfreibetrag_euro=1e15),
        sv=replace(
            config.sv,
            rente_beitragssatz=0.0,
            minijob_rente_arbeitgebersatz=0.0,
            arbeitslosen_beitragssatz=0.0,
            kranken_beitragssatz=0.0,
            kranken_beitragssatz_ermaessigt=0.0,
            kranken_zusatzbeitragssatz=0.0,
            pflege_beitragssatz=0.0,
        ),
    )


def config_with_flat_tax(rate: float) -> FinevConfig:
    """Return the configuration without contributions and with a flat tax.

    Every euro of taxable income is taxed at the rate, without allowances, so
    a test of the tax base can use simple numbers.
    """
    config = config_without_charges()
    return replace(
        config,
        est=replace(
            config.est,
            grundfreibetrag_euro=0.0,
            zone_2_bis_euro=0.0,
            zone_3_bis_euro=0.0,
            zone_4_bis_euro=0.0,
            zone_5_satz=rate,
            zone_5_abzug_euro=0.0,
            soli_freigrenze_euro=1e15,
            arbeitnehmer_pauschbetrag_euro=0.0,
            renten_pauschbetrag_euro=0.0,
            sonderausgaben_pauschbetrag_euro=0.0,
            altersentlastung_ab_alter=200,
        ),
    )


@pytest.fixture
def no_charges(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the engine without income tax and contributions.

    For tests of the other rules, whose numbers then stay easy to check. The
    charges have tests of their own (``test_forecast_taxes.py``).
    """
    config = config_without_charges()
    monkeypatch.setattr("finev.forecast.get_config", lambda: config)


@pytest.fixture
def flat_tax(monkeypatch: pytest.MonkeyPatch) -> Callable[[float], None]:
    """Return a function that gives the engine one flat income tax rate."""

    def use(rate: float) -> None:
        config = config_with_flat_tax(rate)
        monkeypatch.setattr("finev.forecast.get_config", lambda: config)

    return use
