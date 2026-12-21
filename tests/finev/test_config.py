import json
from pathlib import Path

import pytest

from finev.config import CONFIG_PATH, StepTable, get_config, load_config


@pytest.mark.spec("TAX-01")
def test_config_loads_expected_values() -> None:
    config = get_config()

    assert config.drv.rentenabschlag_pro_jahr == pytest.approx(0.036)
    assert config.drv.brutto_rente_steuersatz == pytest.approx(0.16)
    assert config.vbl.rente_pro_punkt_euro == pytest.approx(4.0)
    assert config.vbl.brutto_rente_steuersatz == pytest.approx(0.16)
    assert config.etf.taxable_share == pytest.approx(0.7)
    assert config.etf.steuerfreibetrag_euro == pytest.approx(1000.0)
    assert config.capital_gains_tax_rate == pytest.approx(0.25 * (1 + 0.055))
    assert config.insolvency.schwelle_euro == pytest.approx(100_000.0)


@pytest.mark.spec("INH-02")
def test_inheritance_tax_below_freibetrag_returns_zero() -> None:
    config = get_config()
    # Kind Freibetrag = 400 000 €; 100 000 € is below it.
    assert config.inheritance_tax.compute_tax(
        100_000.0, "kind"
    ) == pytest.approx(0.0)


@pytest.mark.spec("INH-02")
def test_inheritance_tax_klasse_i_brackets() -> None:
    config = get_config()
    # Kind: taxable = 500 000 - 400 000 = 100 000 € -> bis 300 000 bracket -> 11%
    assert config.inheritance_tax.compute_tax(
        500_000.0, "kind"
    ) == pytest.approx(100_000.0 * 0.11)
    # Kind: taxable = 1 000 000 - 400 000 = 600 000 € -> bis 600 000 bracket -> 15%
    # (600 000 <= 600 000, so it falls in the bis_600k bracket, not bis_6m)
    assert config.inheritance_tax.compute_tax(
        1_000_000.0, "kind"
    ) == pytest.approx(600_000.0 * 0.15)


@pytest.mark.spec("INH-02")
def test_inheritance_tax_ehegatte_freibetrag() -> None:
    config = get_config()
    # Ehegatte Freibetrag = 500 000 €; gross = 500 000 € -> zero tax.
    assert config.inheritance_tax.compute_tax(
        500_000.0, "ehegatte"
    ) == pytest.approx(0.0)


@pytest.mark.spec("INH-02")
def test_inheritance_tax_klasse_ii() -> None:
    config = get_config()
    # Klasse II Freibetrag = 20 000 €; gross = 100 000 €; taxable = 80 000 €.
    # bis 300 000 bracket -> 20%
    assert config.inheritance_tax.compute_tax(
        100_000.0, "klasse_ii"
    ) == pytest.approx(80_000.0 * 0.20)


@pytest.mark.spec("INH-02")
def test_inheritance_tax_klasse_iii() -> None:
    config = get_config()
    # Klasse III Freibetrag = 20 000 €; gross = 100 000 €; taxable = 80 000 €.
    # bis 300 000 bracket -> 30%
    assert config.inheritance_tax.compute_tax(
        100_000.0, "klasse_iii"
    ) == pytest.approx(80_000.0 * 0.30)


def test_inheritance_tax_unknown_relationship_raises() -> None:
    config = get_config()
    with pytest.raises(KeyError):
        config.inheritance_tax.compute_tax(100_000.0, "unknown")


def _write_config(path: Path, **changes: object) -> Path:
    raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    target = path / "config.json"
    target.write_text(json.dumps(raw | changes), encoding="utf-8")
    return target


@pytest.mark.parametrize(
    "changes",
    [
        {"EST_ZONE_2_BIS_EURO": 5_000.0},
        {"EST_ZONE_4_SATZ": 42.0},
        {"EST_GRUNDFREIBETRAG_EURO": 0.0},
        {"EST_ERTRAGSANTEIL_AB_RENTENBEGINN_ALTER": {}},
        {"EST_ERTRAGSANTEIL_AB_RENTENBEGINN_ALTER": {"60": 22.0}},
        {"EST_ERTRAGSANTEIL_AB_RENTENBEGINN_ALTER": {"61": 0.2, "60": 0.2}},
        {"EST_ALTERSENTLASTUNG_SATZ_AB_JAHR": {"2026": 12.8}},
        {"EST_ALTERSENTLASTUNG_SATZ_AB_JAHR": {"2026": 0.128}},
        {"EST_ALTERSENTLASTUNG_HOECHSTBETRAG_EURO_AB_JAHR": {"2026": -1}},
        {"SV_RENTE_BEITRAGSSATZ": 18.6},
        {"SV_KRANKEN_BEITRAGSSATZ_ERMAESSIGT": 14.0},
        {"SV_MINIJOB_GRENZE_MONAT_EURO": 2_500.0},
    ],
)
def test_invalid_tax_parameters_are_rejected(
    tmp_path: Path, changes: dict[str, object]
) -> None:
    with pytest.raises(ValueError):
        load_config(_write_config(tmp_path, **changes))


def test_step_table_returns_the_row_a_key_falls_into() -> None:
    table = StepTable(starts=(60, 62, 63), values=(0.22, 0.21, 0.20))
    assert [table.at(age) for age in (50, 60, 61, 62, 99)] == [
        0.22,
        0.22,
        0.22,
        0.21,
        0.20,
    ]


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
@pytest.mark.parametrize(
    "key", ["EST_SOLI_FREIGRENZE_EURO", "DRV_RENTE_PRO_RENTENPUNKT_EURO"]
)
def test_values_that_are_not_finite_are_rejected(
    tmp_path: Path, key: str, value: float
) -> None:
    with pytest.raises(ValueError, match="finite"):
        load_config(_write_config(tmp_path, **{key: value}))
