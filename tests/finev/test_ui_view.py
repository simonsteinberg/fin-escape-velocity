"""Unit tests for the pure UI presentation helpers."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd
import pytest

from finev.forecast import first_year_tax_saving, forecast_wealth
from finev.i18n import TRANSLATIONS, make_translator
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)
from finev.retirement import (
    WITHDRAWAL_LIMIT,
    EarliestAge,
    HighestWithdrawal,
    RetirementAnswers,
)
from finev.ui_view import (
    SERIES_COLOR_COUNT,
    add_scenario_band,
    asset_value_columns,
    bav_payout_note,
    chart_series,
    depot_contribution_hint,
    depot_subsidy_note,
    depot_text_values,
    export_csv_filename,
    favicon_svg,
    forecast_csv,
    forecast_table_columns,
    inline_logo_svg,
    retirement_texts,
    yearly_display_frame,
    yearly_scenario_band,
)


def test_favicon_svg_returns_inline_svg() -> None:
    svg = favicon_svg()
    # NiceGUI only treats a string starting with "<svg" as an inline favicon.
    assert svg.lstrip().startswith("<svg")
    assert "</svg>" in svg


def test_inline_logo_svg_scales_root_dimensions_to_container() -> None:
    svg = inline_logo_svg()
    # The fixed 128px root dimensions are replaced so the icon fills its box.
    assert 'width="128"' not in svg
    assert 'height="128"' not in svg
    assert 'width="100%"' in svg
    assert 'height="100%"' in svg
    # Inner drawing attributes (e.g. the gradient stops) must be left untouched.
    assert "stop-color=" in svg
    assert svg.lstrip().startswith("<svg")


def test_asset_value_columns_excludes_inheritance_and_appends_total() -> None:
    assets = [
        Asset("ETF", AssetType.ETF, 100.0),
        Asset("Cash", AssetType.CASH, 50.0),
        Asset(
            "Erbe",
            AssetType.INHERITANCE,
            0.0,
            inheritance_gross_amount=1000.0,
        ),
    ]
    assert asset_value_columns(assets) == ["ETF", "Cash", "total"]


def test_forecast_table_columns_has_fixed_then_value_columns() -> None:
    columns = forecast_table_columns(["ETF", "total"])
    names = [column["name"] for column in columns]
    assert names == [
        "year_index",
        "age",
        "net_cashflow",
        "taxes",
        "ETF",
        "total",
    ]
    # The age column is intentionally not sortable; everything else is.
    age_column = next(c for c in columns if c["name"] == "age")
    assert age_column["sortable"] is False
    assert all(c["sortable"] is True for c in columns if c["name"] != "age")


@pytest.mark.parametrize(
    ("language", "label"),
    [("en", "State subsidy p.a."), ("de", "Förderung p. a.")],
)
def test_forecast_table_columns_add_the_yearly_depot_subsidy(
    language: str, label: str
) -> None:
    columns = forecast_table_columns(
        ["AVD", "total"], make_translator(language), has_depot_subsidy=True
    )
    assert [c["name"] for c in columns][3:5] == ["taxes", "depot_subsidy"]
    assert columns[4]["label"] == label


@pytest.mark.parametrize("start_month", [0, 1, 7, 11])
def test_yearly_subsidy_does_not_depend_on_the_start_month(
    start_month: int,
) -> None:
    df = forecast_wealth(
        UserProfile(
            current_age_years=40,
            current_age_months=start_month,
            retirement_age=67,
            end_age=67,
        ),
        [
            Asset(
                name="AVD",
                asset_type=AssetType.ALTERSVORSORGEDEPOT,
                current_value=0,
                monthly_contribution=150,
            ),
            Asset(name="Cash", asset_type=AssetType.CASH, current_value=0),
        ],
    )

    yearly = yearly_display_frame(df).set_index("age_years")

    assert yearly.loc[42:66, "depot_subsidy"].tolist() == pytest.approx(
        [540] * 25
    )
    assert set(yearly.loc[42:66, "net_cashflow"]) == {12 * 150.0}


@pytest.mark.spec("FCST-08")
def test_yearly_cashflow_and_taxes_are_sums_up_to_the_row() -> None:
    # Start at 60 years 9 months: 61 has the sum of three months. The car is
    # bought in the month of the 62nd birthday, the estate is taxed at 63.
    df = forecast_wealth(
        UserProfile(
            current_age_years=60,
            current_age_months=9,
            retirement_age=65,
            end_age=65,
        ),
        [
            Asset(
                "Cash",
                AssetType.CASH,
                50_000,
                annual_gain_rate=0.0,
                monthly_contribution=100,
            ),
            Asset(
                "Car",
                AssetType.INVESTMENT,
                0,
                investment_amount=20_000,
                investment_age=62,
            ),
            Asset(
                "Estate",
                AssetType.INHERITANCE,
                0,
                inheritance_gross_amount=500_000,
                inheritance_age=63,
            ),
        ],
    )
    yearly = yearly_display_frame(df).set_index("age_years")

    assert yearly["net_cashflow"].tolist() == pytest.approx(
        [0, 300, 1_200 - 20_000, 1_200 + 489_000, 1_200, 1_100]
    )
    assert yearly["taxes"].tolist() == pytest.approx([0, 0, 0, 11_000, 0, 0])
    # The balances stay those of the birthday month.
    assert yearly.loc[62, "Cash"] == pytest.approx(31_500)
    # The export keeps the monthly values.
    month = forecast_csv(df).splitlines()[1 + 3 + 12].split(",")
    assert month[:4] == ["15", "62", "0", "-19900"]


@pytest.mark.spec("FCST-08")
def test_yearly_taxes_include_the_months_between_the_birthdays() -> None:
    df = pd.DataFrame(
        {
            "month_index": range(25),
            "age_years": [60 + month // 12 for month in range(25)],
            "age_months": [month % 12 for month in range(25)],
            "net_cashflow": 0.0,
            "taxes": [0.0] + [10.0] * 11 + [1.0] + [20.0] * 11 + [2.0],
            "total": 0.0,
        }
    )
    assert yearly_display_frame(df)["taxes"].tolist() == [0, 111, 222]


@pytest.mark.parametrize(
    ("language", "labels"),
    [
        ("en", ["Net Cashflow p.a.", "Taxes p.a."]),
        ("de", ["Netto-Cashflow p. a.", "Steuern p. a."]),
    ],
)
@pytest.mark.spec("FCST-08")
def test_yearly_sums_are_labelled_per_year(
    language: str, labels: list[str]
) -> None:
    columns = forecast_table_columns(["total"], make_translator(language))
    assert [c["label"] for c in columns[2:4]] == labels


def test_forecast_table_columns_translates_fixed_labels() -> None:
    from finev.i18n import make_translator

    columns = forecast_table_columns(["ETF", "total"], make_translator("de"))
    labels = {c["name"]: c["label"] for c in columns}
    # Fixed columns are localized; per-asset value columns keep their names.
    assert labels["year_index"] == "Jahr"
    assert labels["net_cashflow"] == "Netto-Cashflow p. a."
    assert labels["ETF"] == "ETF"
    assert labels["total"] == "total"


def test_forecast_csv_keeps_all_columns_and_rows_without_index() -> None:
    frame = pd.DataFrame(
        {
            "month_index": [0, 1],
            "age_years": [40, 40],
            "net_cashflow": [0.0, 100.0],
            "ETF": [1000.0, 1100.0],
            "total": [1000.0, 1100.0],
        }
    )

    csv = forecast_csv(frame)

    lines = csv.strip().splitlines()
    # Header carries every backend column; the pandas index is not exported.
    assert lines[0] == "month_index,age_years,net_cashflow,ETF,total"
    # One row per month is preserved (header + two data rows).
    assert len(lines) == 3
    assert lines[1] == "0,40,0,1000,1000"


def test_forecast_csv_rounds_euro_columns_to_integers() -> None:
    frame = pd.DataFrame(
        {
            "month_index": [0, 1],
            "age_years": [40, 40],
            "net_cashflow": [12.4, -50.6],
            "ETF": [1000.5, 1100.49],
            "total": [1000.5, 1049.89],
        }
    )

    lines = forecast_csv(frame).strip().splitlines()

    # EURO floats are rounded to whole euros and rendered without a decimal
    # point; integer age/index columns are untouched. (0.5 rounds to even.)
    assert lines[1] == "0,40,12,1000,1000"
    assert lines[2] == "1,40,-51,1100,1050"


def test_export_csv_filename_is_timestamped() -> None:
    moment = datetime(2026, 6, 6, 15, 30, 0)
    assert export_csv_filename(moment) == "wealth-forecast-20260606-153000.csv"


def test_export_csv_filename_defaults_to_now() -> None:
    name = export_csv_filename()
    assert name.startswith("wealth-forecast-")
    assert name.endswith(".csv")


def test_chart_series_builds_one_smooth_line_per_column() -> None:
    frame = pd.DataFrame(
        {
            "ETF": [1.0, 2.0, 3.0],
            "total": [1.0, 2.0, 3.0],
            "ignored": [9.0, 9.0, 9.0],
        }
    )
    series = chart_series(frame, ["ETF", "total"])
    assert [s["name"] for s in series] == ["ETF", "total"]
    assert series[0]["data"] == [1.0, 2.0, 3.0]
    assert all(s["type"] == "line" and s["smooth"] for s in series)


def test_chart_series_clamps_non_positive_values_in_log_scale() -> None:
    frame = pd.DataFrame(
        {
            # Above the axis bottom, below it but positive, then non-positive.
            "total": [5000.0, 500.0, 1.0, 0.0, -200.0],
        }
    )

    linear = chart_series(frame, ["total"], log_scale=False)
    assert linear[0]["data"] == [5000.0, 500.0, 1.0, 0.0, -200.0]

    logarithmic = chart_series(frame, ["total"], log_scale=True)
    # Only the 1 EUR value floor matters: non-positive values clamp up to 1 so
    # the log axis stays well-defined. Positive values (incl. 500, which is below
    # the 1000 EUR axis bottom) pass through and slide off the chart on their own.
    assert logarithmic[0]["data"] == [5000.0, 500.0, 1.0, 1, 1]


@pytest.mark.parametrize("language", ["en", "de"])
def test_depot_texts_fill_every_placeholder(language: str) -> None:
    translate = make_translator(language)
    values = depot_text_values()
    for key in TRANSLATIONS[language]:
        if key.startswith("asset.avd_") and "note" not in key:
            assert "{" not in translate(key).format(**values)


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("en", "choose a later start age"),
        ("de", "wähle ein späteres Alter"),
    ],
)
def test_depot_payout_help_explains_a_skipped_one_time_payment(
    language: str, expected: str
) -> None:
    assert expected in make_translator(language)("asset.avd_payout_help")


def _note(
    age: int = 40,
    retirement_age: int = 67,
    rate: float = 0.0,
    **fields: Any,
) -> str:
    depot = Asset(
        **(
            {
                "name": "AVD",
                "asset_type": AssetType.ALTERSVORSORGEDEPOT,
                "current_value": 0.0,
                "monthly_contribution": 150.0,
            }
            | fields
        )
    )
    return depot_subsidy_note(
        depot,
        age * 12,
        retirement_age * 12,
        lambda deduction: rate * deduction,
        make_translator("en"),
    )


def test_depot_note_announces_the_contribution_cap() -> None:
    def note(monthly: float, growth: float, age: int = 40) -> str:
        return _note(
            age,
            monthly_contribution=monthly,
            monthly_contribution_growth_rate=growth,
        )

    assert "maximum" not in note(150, 0)
    assert "From forecast year 4 on" in note(500, 0.05)
    assert "From forecast year 2 on" in note(570, 0.05)
    assert "at most 6,840 EUR" in note(600, 0)
    # The cap would be reached in year 89, long after the last contribution.
    assert "maximum" not in note(100, 0.02, age=52)


def test_depot_note_names_a_missing_or_reached_child_benefit_age() -> None:
    assert "until you enter your age" in _note(avd_children=1)
    assert "already reached" in _note(
        avd_children=1, avd_child_benefit_end_age=40
    )
    assert "Kindergeld" not in _note(
        avd_children=1, avd_child_benefit_end_age=41
    )
    assert "Kindergeld" not in _note(avd_child_benefit_end_age=40)


def test_depot_note_shows_a_refund_only_if_there_is_one() -> None:
    assert "no tax refund" in _note()
    # 10% of 2,340 EUR is less than the allowance of 540 EUR.
    assert "no tax refund" in _note(rate=0.1)
    assert "about 443 EUR tax refund to you" in _note(rate=0.42)


@pytest.mark.parametrize(
    ("age", "retirement", "on", "expected"),
    [
        (40, 60, False, "Contributions stop when you retire at 60."),
        (40, 60, True, "until the payout starts at 67"),
        (62, 60, False, "Contributions have stopped"),
        (62, 60, True, "until the payout starts at 67"),
        (40, 67, False, "No effect"),
        (40, 68, True, "No effect"),
        (67, 60, True, "No effect"),
    ],
)
def test_depot_contribution_hint_says_what_the_switch_does(
    age: int, retirement: int, on: bool, expected: str
) -> None:
    depot = Asset(
        "AVD",
        AssetType.ALTERSVORSORGEDEPOT,
        0.0,
        avd_contribute_after_retirement=on,
    )
    for language, debt_rule in (
        ("en", "Nothing is paid in while you have debt"),
        ("de", "Solange du Schulden hast, wird nichts eingezahlt"),
    ):
        hint = depot_contribution_hint(
            depot, age * 12, retirement * 12, make_translator(language)
        )
        assert "{" not in hint
        assert (debt_rule in hint) == ("until the payout" in expected)
        if language == "en":
            assert expected in hint
            # The assumption is stated wherever it affects the result.
            assert ("subsidy continues" in hint) == (
                "until the payout" in expected
            )


def test_depot_note_without_any_contribution_month() -> None:
    assert "Nothing is paid in" in _note(67)
    assert "Nothing is paid in" in _note(66, avd_payout_start_age=66)


@pytest.mark.parametrize("age", [23, 40, 52, 66])
@pytest.mark.parametrize("end_age", [None, 50, 55])
@pytest.mark.parametrize(
    ("monthly", "growth", "salary"),
    [(150, 0.0, 95_000), (10, -0.01, 0), (570, 0.05, 40_000)],
)
def test_depot_note_agrees_with_the_forecast(
    age: int, end_age: int | None, monthly: float, growth: float, salary: float
) -> None:
    depot = Asset(
        name="AVD",
        asset_type=AssetType.ALTERSVORSORGEDEPOT,
        current_value=0,
        annual_gain_rate=0,
        monthly_contribution=monthly,
        monthly_contribution_growth_rate=growth,
        avd_children=2,
        avd_child_benefit_end_age=end_age,
    )
    cash = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=0,
        annual_gain_rate=0,
    )
    profile = UserProfile(
        current_age_years=age,
        retirement_age=67,
        end_age=90,
        average_inflation_rate=0.0,
    )
    pension = StatePension(0, annual_income=salary)
    df = forecast_wealth(
        profile, [depot, cash], WithdrawalPlan(state_pension=pension)
    )
    saving = first_year_tax_saving(profile, pension)
    note = depot_subsidy_note(
        depot, age * 12, 67 * 12, saving, make_translator("en")
    )
    cash_after_year = df["Cash"].iloc[12]

    if age == 66:
        # Contributions stop in month 12, where the payout already begins.
        assert f"First year: {11 * monthly:,.0f} EUR paid in" in note
        return
    paid = 12 * monthly
    allowance = df["AVD"].iloc[12] - paid
    assert f"First year: {paid:,.0f} EUR paid in" in note
    assert f"{allowance:,.0f} EUR allowance" in note
    if salary > 90_000:
        assert cash_after_year > 200
    if round(cash_after_year):
        assert f"{cash_after_year:,.0f} EUR tax refund" in note


@pytest.mark.parametrize(("months", "refund"), [(10, True), (11, False)])
def test_depot_note_promises_no_refund_if_the_first_payment_is_in_retirement(
    months: int, refund: bool
) -> None:
    profile = UserProfile(
        current_age_years=61, current_age_months=months, retirement_age=62
    )
    saving = first_year_tax_saving(
        profile, StatePension(0, annual_income=60_000)
    )
    assert (saving(2_340) > 540) is refund


def test_chart_series_dashes_lines_once_the_palette_repeats() -> None:
    names = [f"asset {n}" for n in range(SERIES_COLOR_COUNT + 1)]
    frame = pd.DataFrame({name: [1.0] for name in names})

    styles = [s["lineStyle"]["type"] for s in chart_series(frame, names)]

    assert styles == ["solid"] * SERIES_COLOR_COUNT + ["dashed"]


def _lines(log_scale: bool = False) -> list[dict[str, Any]]:
    frame = pd.DataFrame({"World": [5, 6], "total": [1500, -20_000]})
    return chart_series(frame, ["World", "total"], log_scale)


_BAND = pd.DataFrame(
    {
        "lower": [1000, -30_000],
        "upper": [1500, -20_000],
        "scenario": [1000, -30_000],
    }
)


@pytest.mark.spec("SCEN-03")
def test_scenario_band_is_an_unlisted_area_behind_unchanged_lines() -> None:
    lines = _lines()

    *shown, area = add_scenario_band(lines, _BAND, make_translator("en"))

    # Only the total's tooltip changes; order, names and data stay.
    assert shown[0] == lines[0]
    assert {k: v for k, v in shown[1].items() if k != "tooltip"} == lines[1]
    # The shared name gives the area the color and legend entry of the total.
    assert area["name"] == "total"
    assert area["type"] == "custom"
    assert area["data"] == [[0, 1000, 1500], [1, -30_000, -20_000]]
    assert area["tooltip"] == {"show": False}
    assert area["silent"] is True
    assert area["z"] < 2  # the default of the lines


@pytest.mark.parametrize(
    ("language", "entry"),
    [
        ("en", "1,500 (scenario: 1,000)"),
        ("de", "1,500 (Szenario: 1,000)"),
    ],
)
@pytest.mark.spec("SCEN-03")
def test_total_tooltip_names_the_scenario(language: str, entry: str) -> None:
    series = add_scenario_band(_lines(), _BAND, make_translator(language))
    formatter = series[1]["tooltip"][":valueFormatter"]
    assert f'"{entry}"' in formatter
    assert "-30,000" in formatter


@pytest.mark.spec("SCEN-03")
def test_scenario_band_uses_the_value_floor_on_a_log_axis() -> None:
    series = add_scenario_band(
        _lines(log_scale=True), _BAND, make_translator("en"), log_scale=True
    )
    assert series[-1]["data"] == [[0, 1000, 1500], [1, 1, 1]]
    # The tooltip names the real scenario total, not the clamped one.
    assert "1 (scenario: -30,000)" in series[1]["tooltip"][":valueFormatter"]


@pytest.mark.spec("SCEN-03")
def test_yearly_band_lies_between_the_two_totals() -> None:
    monthly = pd.DataFrame(
        {
            "month_index": range(30),
            "age_years": [(40 * 12 + 1 + month) // 12 for month in range(30)],
            "age_months": [(1 + month) % 12 for month in range(30)],
            "total": 0.0,
        }
    )
    total = pd.Series([10.0] * 30)
    # The scenario total crosses the total.
    scenario = pd.Series([float(month) for month in range(30)])

    band = yearly_scenario_band(total, scenario, yearly_display_frame(monthly))

    assert band["scenario"].tolist() == [0, 11, 23]
    assert band["lower"].tolist() == [0, 10, 10]
    assert band["upper"].tolist() == [10, 11, 23]


_RETIREMENT_PROFILE = UserProfile(
    current_age_years=60, retirement_age=65, end_age=90
)


@pytest.mark.parametrize(
    ("language", "texts"),
    [
        (
            "en",
            (
                "50",
                "/ 53 (+3)",
                "Later is not always better: at 70 you would have to borrow.",
                "2,450 EUR",
                "/ 2,980 EUR (+530 EUR)",
            ),
        ),
        (
            "de",
            (
                "50",
                "/ 53 (+3)",
                "Später ist nicht immer besser: Mit 70 müsstest du dir Geld "
                "leihen.",
                "2,450 EUR",
                "/ 2,980 EUR (+530 EUR)",
            ),
        ),
    ],
)
@pytest.mark.spec("RET-07", "RET-09")
def test_retirement_texts_show_the_scenario_with_its_difference(
    language: str, texts: tuple[str, ...]
) -> None:
    profile = UserProfile(current_age_years=40, retirement_age=65, end_age=90)
    answers = RetirementAnswers(
        EarliestAge(entered=50, scenario=53, fails_again_at=70),
        HighestWithdrawal(entered=2_450, scenario=2_980),
        has_scenario=True,
    )

    result = retirement_texts(answers, profile, make_translator(language))

    assert (
        result.age,
        result.age_scenario,
        result.age_note,
        result.withdrawal,
        result.withdrawal_scenario,
    ) == texts


@pytest.mark.spec("RET-09")
def test_retirement_texts_name_a_lower_scenario_with_a_minus() -> None:
    profile = UserProfile(current_age_years=40, retirement_age=65, end_age=90)
    answers = RetirementAnswers(
        EarliestAge(entered=53, scenario=50, fails_again_at=None),
        HighestWithdrawal(entered=2_980, scenario=2_450),
        has_scenario=True,
    )

    result = retirement_texts(answers, profile, make_translator("en"))

    assert result.age_scenario == "/ 50 (-3)"
    assert result.withdrawal_scenario == "/ 2,450 EUR (-530 EUR)"


@pytest.mark.spec("RET-09")
def test_retirement_texts_without_a_number_have_no_difference() -> None:
    answers = RetirementAnswers(
        EarliestAge(entered=63, scenario=None, fails_again_at=None),
        HighestWithdrawal(entered=0, scenario=WITHDRAWAL_LIMIT),
        has_scenario=True,
    )

    result = retirement_texts(
        answers, _RETIREMENT_PROFILE, make_translator("en")
    )

    assert result.age_scenario == "/ no age up to 90"
    assert result.withdrawal == "less than 10 EUR"
    assert result.withdrawal_scenario == "/ 1,000,000,000 EUR or more"


@pytest.mark.spec("RET-09")
def test_retirement_texts_right_away_keeps_the_difference() -> None:
    answers = RetirementAnswers(
        EarliestAge(entered=63, scenario=60, fails_again_at=None),
        HighestWithdrawal(entered=1_000, scenario=1_000),
        has_scenario=True,
    )

    result = retirement_texts(
        answers, _RETIREMENT_PROFILE, make_translator("de")
    )

    assert result.age_scenario == "/ 60 (ab sofort) (-3)"
    assert result.withdrawal_scenario == "/ 1,000 EUR (\u00b10 EUR)"


@pytest.mark.spec("RET-07", "RET-09")
def test_retirement_texts_without_a_scenario_or_a_solution() -> None:
    answers = RetirementAnswers(
        EarliestAge(entered=None, scenario=None, fails_again_at=None),
        HighestWithdrawal(entered=0, scenario=None),
        has_scenario=False,
    )

    result = retirement_texts(
        answers, _RETIREMENT_PROFILE, make_translator("en")
    )

    assert (result.age, result.age_scenario, result.age_note) == (
        "no age up to 90",
        "",
        "",
    )
    assert (result.withdrawal, result.withdrawal_scenario) == (
        "less than 10 EUR",
        "",
    )


@pytest.mark.parametrize(
    ("age_months", "option", "text"),
    [
        (66 * 12 + 11, "monthly", ""),
        (67 * 12, "monthly", "starts in the first month"),
        (84 * 12 + 10, "monthly", "starts in the first month"),
        (84 * 12 + 11, "monthly", "already reached the end age"),
        (90 * 12, "monthly", "already reached the end age"),
        (90 * 12, "lump_sum", "starts in the first month"),
    ],
)
@pytest.mark.spec("BAV-09")
def test_a_note_explains_a_bav_payout_that_is_already_due(
    age_months: int, option: str, text: str
) -> None:
    bav = Asset(
        "bAV", AssetType.BAV, 1_000.0, bav_strategy=BAVStrategy(option)
    )
    note = bav_payout_note(bav, age_months, make_translator("en"))
    assert (text in note) if text else note == ""


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.spec("BAV-11")
def test_the_bav_help_explains_tax_and_insurance(language: str) -> None:
    text = make_translator(language)("asset.bav_payout_help")
    assert "{" not in text
    for topic in {
        "en": ("taxed as income", "1/120", "taxed income"),
        "de": ("als Einkommen versteuert", "1/120", "versteuertem"),
    }[language]:
        assert topic in " ".join(text.split())
