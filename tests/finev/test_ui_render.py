"""Rendering tests for the per-type asset-row editor.

``_render_asset_row`` builds a different set of widgets for every asset type,
and none of the handler-level tests touch that branching. These build the
widget tree in a headless NiceGUI client (no browser, no server) and assert on
the labels that come out, so a type whose inputs silently stop rendering fails
the suite instead of the eye.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from nicegui import Client, ui

from finev.i18n import TRANSLATIONS, make_translator
from finev.models import AssetType, BAVStrategy
from finev.ui import _render_asset_row, _WealthPage, build_wealth_page
from finev.ui_scenario import asset_fields
from finev.ui_state import new_asset_row, normalize_asset_row


def _ages() -> tuple[int, int]:
    """Current age and retirement age, in months, of the rendered rows."""
    return 40 * 12, 67 * 12


def _no_saving(_deduction: float) -> float:
    """Tax saving of a person without taxable income."""
    return 0.0


def _rendered_labels(**row_overrides: Any) -> list[str]:
    """Return the input labels a row renders, in creation order.

    Args:
        **row_overrides: Fields to override on a fresh default asset row.

    Returns:
        The ``label`` prop of every widget the row created, plus the text of
        text-carrying elements (checkbox captions).
    """
    row = new_asset_row()
    row.update(row_overrides)
    labels: list[str] = []

    def page() -> None:
        _render_asset_row(
            0,
            row,
            lambda *_args: None,
            lambda *_args: None,
            make_translator("en"),
            _ages,
            lambda: _no_saving,
        )

    async def build() -> None:
        client = Client(page, request=None)
        with client:
            page()
        for element in client.elements.values():
            label = element._props.get("label")
            if isinstance(label, str) and label:
                labels.append(label)
            aria_label = element._props.get("aria-label")
            if isinstance(element, ui.slider) and aria_label:
                labels.append(str(aria_label))
            text = getattr(element, "text", None)
            if text:
                labels.append(str(text))

    asyncio.run(build())
    return labels


@pytest.mark.parametrize(
    ("asset_type", "expected"),
    [
        (
            AssetType.ETF,
            ["Current value", "Monthly contribution"],
        ),
        (
            AssetType.CASH,
            ["Current value", "Monthly contribution"],
        ),
        (AssetType.INHERITANCE, ["Gross amount", "Age at receipt"]),
        (AssetType.VBL_KLASSIK, ["Input", "Pension start age"]),
        (AssetType.INVESTMENT, ["Purchase price", "Age at purchase"]),
        pytest.param(
            AssetType.PART_TIME_INCOME,
            ["Start age", "End age", "Monthly gross income"],
            marks=pytest.mark.spec("JOB-08"),
        ),
        (
            AssetType.ALTERSVORSORGEDEPOT,
            [
                "Monthly contribution",
                "Children with Kindergeld",
                "Payout start age (65 to 70)",
                "Payout plan ends at age (min. 85)",
            ],
        ),
    ],
)
def test_row_renders_its_type_specific_inputs(
    asset_type: AssetType, expected: list[str]
) -> None:
    labels = _rendered_labels(type=asset_type.value)

    assert "Name" in labels
    assert "Type" in labels
    for label in expected:
        assert label in labels


def test_contribution_adaption_renders_for_every_paying_type() -> None:
    # ETF, bAV and Cash all take contributions, so all three must offer the
    # adaption input next to it (this is what lets the daily account save).
    for asset_type in (AssetType.ETF, AssetType.BAV, AssetType.CASH):
        labels = _rendered_labels(type=asset_type.value)
        assert "Annual contribution change (%)" in labels, asset_type


def test_investment_shows_loan_fields_only_when_financed() -> None:
    one_time = _rendered_labels(
        type=AssetType.INVESTMENT.value, investment_kind="one_time"
    )
    financed = _rendered_labels(
        type=AssetType.INVESTMENT.value, investment_kind="long_term"
    )

    assert "Loan interest (% p.a.)" not in one_time
    assert "Monthly repayment" not in one_time
    assert "Loan interest (% p.a.)" in financed
    assert "Monthly repayment" in financed


def test_depot_shows_lump_sum_fields_only_for_that_option() -> None:
    depot = AssetType.ALTERSVORSORGEDEPOT.value
    monthly = _rendered_labels(type=depot)
    lump_sum = _rendered_labels(type=depot, avd_payout_option="lump_sum")

    assert "One-time payment (%, max. 30)" not in monthly
    assert "One-time payment (%, max. 30)" in lump_sum
    assert not any("tax rate" in label.lower() for label in lump_sum)


@pytest.mark.spec("BAV-11")
def test_bav_shows_the_end_age_only_for_the_monthly_payout() -> None:
    bav = AssetType.BAV.value
    monthly = _rendered_labels(type=bav, bav_strategy="monthly")
    lump_sum = _rendered_labels(type=bav, bav_strategy="lump_sum")

    for labels in (monthly, lump_sum):
        assert "bAV retirement age" in labels
        assert "Payout" in labels
        assert not any("ETF share" in label for label in labels)
        assert not any("nrealized" in label for label in labels)
        # The help text may mention the tax, but no input may ask for it.
        inputs = [label for label in labels if label.endswith("(%)")]
        assert inputs
        assert not any("tax" in label.lower() for label in inputs)
    assert "Payout ends at age" in monthly
    assert "Payout ends at age" not in lump_sum


@pytest.mark.spec("BAV-09")
def test_bav_row_shows_a_note_only_when_the_payout_is_due(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def check(page: _WealthPage, client: Client) -> None:
        def note_is_visible() -> bool:
            return any(
                isinstance(element, ui.label)
                and element.visible
                and element.text.startswith("The payout starts in the first")
                for element in client.elements.values()
            )

        assert not note_is_visible()
        page.current_age_years.value = 70
        page._commit_profile_edit(70)
        assert note_is_visible()

    _run_on_page(
        monkeypatch,
        tmp_path,
        check,
        name="bAV",
        type=AssetType.BAV.value,
        bav_strategy="monthly",
    )


def test_depot_row_says_where_the_one_time_payment_goes() -> None:
    depot = AssetType.ALTERSVORSORGEDEPOT.value
    text = make_translator("en")("asset.avd_lump_sum_note")

    assert "ETF" in text and "debt" in text
    assert text not in _rendered_labels(type=depot)
    assert text in _rendered_labels(type=depot, avd_payout_option="lump_sum")


def test_depot_switch_keeps_its_value_and_updates_the_hint(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def check(page: _WealthPage, client: Client) -> None:
        def shown(start: str) -> bool:
            return any(
                isinstance(element, ui.label)
                and element.text.startswith(start)
                for element in client.elements.values()
            )

        page.retirement_age.value = 60
        page._commit_profile_edit(60)
        assert shown("Contributions stop when you retire at 60")
        (switch,) = (
            element
            for element in client.elements.values()
            if isinstance(element, ui.switch)
            and element.text == "Keep paying in after early retirement"
        )
        before = [row["AVD"] for row in page.table.rows]
        switch.value = True
        assert page.asset_rows[-1]["avd_contribute_after_retirement"] is True
        assert shown("From retirement until the payout starts at 67")
        assert [row["AVD"] for row in page.table.rows] != before
        # Without an early retirement the switch stays, marked as unused.
        page.retirement_age.value = 67
        page._commit_profile_edit(67)
        assert shown("No effect")
        assert switch.value is True
        saved = json.loads((tmp_path / "state.json").read_text())
        assert saved["assets"][-1]["avd_contribute_after_retirement"] is True

    _run_on_page(monkeypatch, tmp_path, check, monthly_contribution=150)


def test_depot_row_states_the_subsidy() -> None:
    labels = _rendered_labels(
        type=AssetType.ALTERSVORSORGEDEPOT.value,
        monthly_contribution=150,
    )

    assert (
        "First year: 1,800 EUR paid in, 540 EUR allowance into the depot, "
        "no tax refund on top of the allowance."
    ) in labels


def _run_on_page(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    check: Callable[[_WealthPage, Client], None],
    **depot_fields: Any,
) -> None:
    """Run ``check`` on a built default page with an added depot row."""
    monkeypatch.setenv("WEALTH_APP_STATE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setenv("WEALTH_APP_PROFILES_DIR", str(tmp_path / "profiles"))

    async def build() -> None:
        client = Client(lambda: None, request=None)
        with client:
            page = _WealthPage()
            if depot_fields:
                row = new_asset_row() | {
                    "name": "AVD",
                    "type": AssetType.ALTERSVORSORGEDEPOT.value,
                }
                page.asset_rows.append(normalize_asset_row(row | depot_fields))
            page.build()
            check(page, client)

    asyncio.run(build())


def test_depot_note_follows_an_edited_profile_age(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def check(page: _WealthPage, client: Client) -> None:
        def note() -> str:
            (text,) = (
                str(element.text)
                for element in client.elements.values()
                if isinstance(element, ui.label)
                and element.text.startswith("First year")
            )
            return text

        page.current_age_years.value = 40
        page._commit_profile_edit(40)
        assert "1,140 EUR allowance" in note()
        page.current_age_years.value = 52
        page._commit_profile_edit(52)
        assert "540 EUR allowance" in note()
        assert "No child allowance is counted" in note()

    _run_on_page(
        monkeypatch,
        tmp_path,
        check,
        monthly_contribution=150,
        avd_children=2,
        avd_child_benefit_end_age=50,
    )


def test_yearly_table_shows_the_subsidy_apart_from_the_cashflow(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cashflow: dict[str, int] = {}

    def without_depot(page: _WealthPage, _client: Client) -> None:
        assert "depot_subsidy" not in {c["name"] for c in page.table.columns}
        assert "depot_subsidy" not in page.table.rows[1]
        cashflow["without"] = page.table.rows[1]["net_cashflow"]

    def with_depot(page: _WealthPage, _client: Client) -> None:
        labels = {c["name"]: c["label"] for c in page.table.columns}
        assert labels["depot_subsidy"] == "State subsidy p.a."
        row = page.table.rows[2]
        # The allowance, and the refund for a salary of 40,000 EUR: 28.1% of
        # 2,340 EUR less the allowance. The rate falls with inflation.
        assert 540 + 100 < row["depot_subsidy"] < 540 + 118
        # Only the twelve contributions, not the yearly settlement.
        first = page.table.rows[1]
        assert first["net_cashflow"] == cashflow["without"] + 12 * 150
        series = {s["name"] for s in page.chart.options["series"]}
        assert "AVD" in series
        assert "depot_subsidy" not in series

    _run_on_page(monkeypatch, tmp_path / "a", without_depot)
    _run_on_page(
        monkeypatch,
        tmp_path / "b",
        with_depot,
        monthly_contribution=150,
    )


@pytest.mark.spec("UI-09")
def test_partner_income_is_shown_only_for_a_couple(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def check(page: _WealthPage, _client: Client) -> None:
        assert not page._partner_inputs.visible
        single = page.table.rows[-1]["total"]
        page.partner_income.value = 60_000
        page.filing_status.value = "married"
        assert page._partner_inputs.visible
        assert page.table.rows[-1]["total"] != single
        page.filing_status.value = "single"
        assert not page._partner_inputs.visible
        assert page.table.rows[-1]["total"] == single
        # The amount is kept for the next change to "married".
        saved = json.loads((tmp_path / "state.json").read_text())
        assert saved["profile"]["partner_income"] == 60_000

    _run_on_page(monkeypatch, tmp_path, check)


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.spec("UI-09")
def test_labels_say_that_the_withdrawal_is_net(language: str) -> None:
    texts = TRANSLATIONS[language]
    for key in (
        "profile.monthly_withdrawal",
        "retire.withdrawal",
        "retire.withdrawal_at",
        "cashflow.target",
    ):
        assert "net" in texts[key].lower(), key
    gross = {"en": "gross", "de": "brutto"}[language]
    assert gross in texts["asset.job_gross_monthly_income"].lower()


def test_notgroschen_box_is_cash_only() -> None:
    cash = _rendered_labels(type=AssetType.CASH.value)
    etf = _rendered_labels(type=AssetType.ETF.value)

    assert "Emergency fund (Notgroschen)" in cash
    assert "Emergency fund (Notgroschen)" not in etf


def test_notgroschen_reveals_its_options_one_step_at_a_time() -> None:
    plain = _rendered_labels(type=AssetType.CASH.value)
    buffer_ = _rendered_labels(type=AssetType.CASH.value, notgroschen=True)
    adapting = _rendered_labels(
        type=AssetType.CASH.value,
        notgroschen=True,
        notgroschen_keep_inflation=True,
    )

    assert "Buffer amount" not in plain
    assert "Buffer amount" in buffer_
    assert any("0 keeps nothing" in label for label in buffer_)
    # The adaption choice appears only once the row is a buffer, and the rate
    # only once that adaption is actually kept.
    assert "Raise the buffer amount with inflation" not in plain
    assert "Raise the buffer amount with inflation" in buffer_
    assert "Increase of the amount (% p.a.)" not in buffer_
    assert "Increase of the amount (% p.a.)" in adapting


def _values_after_blur(build_ui: Callable[[], None]) -> dict[str, Any]:
    """Enter a many-decimals value into every number input and blur it.

    Args:
        build_ui: Creates the widgets in the current client.

    Returns:
        Per input label, the stored value and the value its format displays.
    """
    results: dict[str, Any] = {}

    async def run() -> None:
        client = Client(lambda: None, request=None)
        with client:
            build_ui()
        for element in list(client.elements.values()):
            if isinstance(element, ui.number) and element.format:
                # Stay inside the limits so only the rounding is observed.
                low = max(element.min, 0)
                element.max = max(element.max, low + 1)
                element.value = low + 0.6789
                element.sanitize()
                results[str(element._props["label"])] = (
                    element.value,
                    float(element.format % (low + 0.6789)),
                )

    asyncio.run(run())
    return results


@pytest.mark.parametrize(
    "row_overrides",
    [
        {"type": AssetType.ETF.value},
        {
            "type": AssetType.CASH.value,
            "notgroschen": True,
            "notgroschen_keep_inflation": True,
        },
        {
            "type": AssetType.BAV.value,
            "bav_strategy": BAVStrategy.LUMP_SUM.value,
        },
        {
            "type": AssetType.BAV.value,
            "bav_strategy": BAVStrategy.MONTHLY.value,
        },
        {"type": AssetType.INHERITANCE.value},
        {"type": AssetType.VBL_KLASSIK.value, "vbl_input_mode": "points"},
        {"type": AssetType.VBL_KLASSIK.value, "vbl_input_mode": "euro"},
        {"type": AssetType.INVESTMENT.value, "investment_kind": "long_term"},
        {"type": AssetType.PART_TIME_INCOME.value},
        {
            "type": AssetType.ALTERSVORSORGEDEPOT.value,
            "avd_payout_option": "lump_sum",
        },
    ],
)
def test_row_number_inputs_store_the_value_they_display(
    row_overrides: dict[str, Any],
) -> None:
    row = new_asset_row()
    row.update(row_overrides)

    values = _values_after_blur(
        lambda: _render_asset_row(
            0,
            row,
            lambda *_args: None,
            lambda *_args: None,
            make_translator("en"),
            _ages,
            lambda: _no_saving,
        )
    )

    assert values
    for label, (stored, displayed) in values.items():
        assert stored == displayed, label


def test_page_number_inputs_store_the_value_they_display(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Otherwise a retirement age typed as 64.6 shows 65 but computes with 64.
    monkeypatch.setenv("WEALTH_APP_STATE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setenv("WEALTH_APP_PROFILES_DIR", str(tmp_path / "profiles"))

    values = _values_after_blur(build_wealth_page)

    assert "Retirement age" in values
    for label, (stored, displayed) in values.items():
        assert stored == displayed, label


_ROW_VARIANTS = [
    {"type": AssetType.ETF.value},
    {"type": AssetType.CASH.value},
    {
        "type": AssetType.CASH.value,
        "notgroschen": True,
        "notgroschen_keep_inflation": True,
    },
    {"type": AssetType.BAV.value, "bav_strategy": BAVStrategy.LUMP_SUM.value},
    {"type": AssetType.BAV.value, "bav_strategy": BAVStrategy.MONTHLY.value},
    {"type": AssetType.INHERITANCE.value},
    {"type": AssetType.VBL_KLASSIK.value, "vbl_input_mode": "points"},
    {"type": AssetType.VBL_KLASSIK.value, "vbl_input_mode": "euro"},
    {"type": AssetType.INVESTMENT.value, "investment_kind": "one_time"},
    {"type": AssetType.INVESTMENT.value, "investment_kind": "long_term"},
    {"type": AssetType.PART_TIME_INCOME.value},
    {"type": AssetType.ALTERSVORSORGEDEPOT.value},
    {
        "type": AssetType.ALTERSVORSORGEDEPOT.value,
        "avd_payout_option": "lump_sum",
    },
]


def _build_row(
    row: dict[str, Any],
    commits: list[tuple[str, Any]],
    check: Callable[[list[ui.element], Any], None],
) -> None:
    """Render one row; a commit stores the value and refreshes the tile.

    Args:
        row: The asset row data to render.
        commits: Collects every committed ``(field, value)``.
        check: Called with the created elements and the scenario tile.
    """
    tiles: list[Any] = []

    def commit(_index: int, field: str, value: Any) -> None:
        commits.append((field, value))
        row[field] = value
        tiles[0].refresh()

    async def build() -> None:
        client = Client(lambda: None, request=None)
        with client:
            _render_asset_row(
                0,
                row,
                commit,
                lambda *_args: None,
                make_translator("en"),
                _ages,
                lambda: _no_saving,
                tiles=tiles,
            )
        check(list(client.elements.values()), tiles[0])

    asyncio.run(build())


@pytest.mark.parametrize("overrides", _ROW_VARIANTS)
@pytest.mark.spec("SCEN-01")
def test_every_number_input_of_a_row_has_a_named_slider(
    overrides: dict[str, Any],
) -> None:
    row = normalize_asset_row(new_asset_row() | overrides)

    def check(elements: list[ui.element], tile: Any) -> None:
        inputs = [
            str(e._props["label"])
            for e in elements
            if isinstance(e, ui.number)
        ]
        names = [
            str(e._props["aria-label"])
            for e in elements
            if isinstance(e, ui.slider)
        ]
        assert names == [f"{label}: scenario slider" for label in inputs]
        assert tuple(tile.sliders) == asset_fields(row)

    _build_row(row, [], check)


def _slider(elements: list[ui.element], label: str) -> ui.slider:
    (slider,) = (
        e
        for e in elements
        if isinstance(e, ui.slider)
        and e._props.get("aria-label") == f"{label}: scenario slider"
    )
    return slider


def _emit(element: ui.element, kind: str, args: Any = None) -> None:
    (listener_id,) = (
        key
        for key, listener in element._event_listeners.items()
        if listener.type == kind
    )
    element._handle_event({"listener_id": listener_id, "args": args})


@pytest.mark.spec("SCEN-01", "SCEN-06", "SCEN-07")
def test_the_scenario_value_follows_the_slider_and_the_input() -> None:
    row = new_asset_row() | {"scenario": {"annual_gain_rate_pct": 9.0}}
    commits: list[tuple[str, Any]] = []

    def check(elements: list[ui.element], tile: Any) -> None:
        slider = _slider(elements, "Annual gain (%)")
        positions = tile.sliders["annual_gain_rate_pct"].positions
        (rate,) = (
            e for e in elements if e._props.get("label") == "Annual gain (%)"
        )
        text = tile.sliders["annual_gain_rate_pct"].text
        assert text.text == "Scenario: 9.0%"
        assert slider._props["label-value"] == "9.0%"
        assert slider._props["marker-labels"] == {
            str(positions.index(6.0)): {"label": "Reset", "classes": ""}
        }
        # While dragging: the text follows, the forecast does not run.
        slider.value = positions.index(7.5)
        assert text.text == "Scenario: 7.5%"
        assert slider._props["label-value"] == "7.5%"
        assert commits == []
        # On release, the scenario value is committed.
        _emit(slider, "change", positions.index(7.5))
        assert commits == [("scenario", {"annual_gain_rate_pct": 7.5})]
        # Reset removes it and puts the slider on the entered value.
        _emit(slider, "reset")
        assert commits[1:] == [("scenario", {})]
        assert slider.value == positions.index(6.0)
        assert slider._props["label-value"] == "6.0%"
        # Without a scenario value, the text follows the typed input.
        rate.value = 8.0  # type: ignore[attr-defined]
        assert text.text == "Scenario: 8.0%"
        assert slider._props["label-value"] == "8.0%"
        assert commits[2:] == []

    _build_row(row, commits, check)


@pytest.mark.spec("SCEN-06")
def test_a_slider_without_an_entered_value_is_disabled_without_bubble() -> (
    None
):
    row = new_asset_row() | {"monthly_contribution": 0.0}

    def check(elements: list[ui.element], _tile: Any) -> None:
        slider = _slider(elements, "Monthly contribution")
        assert not slider.enabled
        assert slider._props["label"] is False
        assert slider._props["label-value"] == ""
        # Nothing to reset: no Reset button below it.
        assert slider._props["marker-labels"] == {}

    _build_row(row, [], check)


@pytest.mark.spec("SCEN-06")
def test_the_reset_button_at_an_end_of_the_track_stays_inside() -> None:
    row = normalize_asset_row(
        new_asset_row()
        | {
            "type": AssetType.ALTERSVORSORGEDEPOT.value,
            "avd_payout_start_age": 70,
        }
    )

    def check(elements: list[ui.element], tile: Any) -> None:
        # 70 is the highest payout start age: the end of the track.
        slider = _slider(elements, "Payout start age (65 to 70)")
        assert tile.sliders["avd_payout_start_age"].positions[-1] == 70
        assert slider._props["marker-labels"] == {
            "5": {"label": "Reset", "classes": "fev-reset-end"}
        }

    _build_row(row, [], check)


@pytest.mark.spec("SCEN-08")
def test_the_payout_start_age_slider_has_only_legal_ages() -> None:
    row = normalize_asset_row(
        new_asset_row() | {"type": AssetType.ALTERSVORSORGEDEPOT.value}
    )

    def check(elements: list[ui.element], tile: Any) -> None:
        slider = _slider(elements, "Payout start age (65 to 70)")
        positions = tile.sliders["avd_payout_start_age"].positions
        assert positions == (65, 66, 67, 68, 69, 70)
        assert slider._props["max"] == len(positions) - 1
        _emit(slider, "change", 5)
        assert row["scenario"] == {"avd_payout_start_age": 70}

    _build_row(row, [], check)


@pytest.mark.spec("SCEN-11")
def test_the_tile_reset_removes_only_the_scenario_of_its_row() -> None:
    row = new_asset_row() | {
        "name": "World",
        "scenario": {"annual_gain_rate_pct": 9.0, "current_value": 0.0},
    }
    commits: list[tuple[str, Any]] = []

    def check(elements: list[ui.element], tile: Any) -> None:
        (button,) = (
            e
            for e in elements
            if e._props.get("aria-label") == "World: reset scenario"
        )
        assert button.text == "Reset scenario"  # type: ignore[attr-defined]
        assert button.enabled
        _click(button)
        assert commits == [("scenario", {})]
        assert row["annual_gain_rate_pct"] == 6.0
        assert not button.enabled
        for slider in tile.sliders.values():
            if not slider.slider.enabled:
                continue
            assert (
                slider.positions[slider._index()]
                == slider.positions[
                    int(next(iter(slider.slider._props["marker-labels"])))
                ]
            )

    _build_row(row, commits, check)


@pytest.mark.spec("SCEN-11")
def test_the_tile_reset_of_the_profile_keeps_the_other_tiles(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    state_path = tmp_path / "state.json"
    state = {
        "assets": [
            new_asset_row()
            | {"name": "World", "scenario": {"annual_gain_rate_pct": 9.0}}
        ],
        "profile": {"scenario": {"average_inflation_rate_pct": 3.0}},
        "withdrawal": {"scenario": {"state_pension_start_age": 65}},
    }
    state_path.write_text(json.dumps(state))

    def check(page: _WealthPage, client: Client) -> None:
        runs: list[bool] = []
        run = page.run_forecast
        monkeypatch.setattr(
            page, "run_forecast", lambda: (runs.append(True), run())
        )
        (button,) = (
            e
            for e in client.elements.values()
            if e._props.get("aria-label") == "Profile: reset scenario"
        )
        _click(button)
        assert runs == [True]
        assert not button.enabled
        saved = json.loads(state_path.read_text())
        assert saved["profile"]["scenario"] == {}
        assert saved["withdrawal"]["scenario"] == {
            "state_pension_start_age": 65
        }
        assert saved["assets"][0]["scenario"] == {"annual_gain_rate_pct": 9.0}
        assert page.average_inflation_rate.value == 2.0

    _run_on_page(monkeypatch, tmp_path, check)


def _forecast_outputs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, **row: Any
) -> tuple[dict[str, Any], str, list[dict[str, Any]], list[str]]:
    """Build the page for one ETF row.

    Returns:
        The chart options, the summary, the table rows and the notifications.
    """
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"assets": [new_asset_row() | row]}))
    monkeypatch.setenv("WEALTH_APP_STATE_PATH", str(path))
    monkeypatch.setenv("WEALTH_APP_PROFILES_DIR", str(tmp_path / "profiles"))
    messages: list[str] = []
    monkeypatch.setattr(
        "finev.ui.ui.notify",
        lambda message, **_kwargs: messages.append(message),
    )
    page = _WealthPage()

    async def build() -> None:
        with Client(lambda: None, request=None):
            page.build()

    asyncio.run(build())
    return (
        page.chart.options,
        page.summary_label.text,
        page.table.rows,
        messages,
    )


@pytest.mark.spec("SCEN-03")
def test_a_slider_adds_an_area_and_leaves_the_rest_unchanged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    row = {"name": "World", "current_value": 100_000.0}
    plain, summary, rows, _ = _forecast_outputs(monkeypatch, tmp_path, **row)
    assert [series["type"] for series in plain["series"]] == ["line", "line"]
    assert all("tooltip" not in series for series in plain["series"])
    assert plain["tooltip"] == {"trigger": "axis"}
    assert "scenario" not in summary

    moved, scenario_summary, scenario_rows, _ = _forecast_outputs(
        monkeypatch, tmp_path, **row, scenario={"annual_gain_rate_pct": 9.0}
    )

    assert [series["type"] for series in moved["series"]] == [
        "line",
        "line",
        "custom",
    ]
    assert moved["series"][1]["data"] == plain["series"][1]["data"]
    assert scenario_rows == rows
    assert scenario_summary.startswith(f"{summary} (scenario: ")


@pytest.mark.spec("SCEN-04")
def test_a_scenario_rate_below_minus_100_is_reported_by_asset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    options, _, _, messages = _forecast_outputs(
        monkeypatch,
        tmp_path,
        name="World",
        annual_gain_rate_pct=-60.0,
        scenario={"annual_gain_rate_pct": -120.0},
    )
    assert options["series"] == []
    assert len(messages) == 1
    assert messages[0] == (
        "Scenario: Asset 'World' annual gain rate must be greater than -100%"
    )


def _click(element: ui.element) -> None:
    """Dispatch a click the way NiceGUI does for a browser message."""
    (listener_id,) = (
        key
        for key, listener in element._event_listeners.items()
        if listener.type == "click"
    )
    element._handle_event({"listener_id": listener_id, "args": {}})


def _in_row(page: _WealthPage, row: int, label: str) -> ui.element:
    """Return the widget of one asset row by its label or accessible name."""
    (element,) = (
        element
        for element in list(page.assets_container)[row].descendants()
        if label
        in (element._props.get("label"), element._props.get("aria-label"))
    )
    return element


def _set_type(page: _WealthPage) -> None:
    _in_row(page, 2, "Type").value = "ETF"  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("act", "names"),
    [
        (
            lambda page: _click(_in_row(page, 2, "Delete asset")),
            ["Same", "Same", "Other"],
        ),
        (
            lambda page: _click(_in_row(page, 2, "Include in forecast")),
            ["Same", "Same", "Extra", "Other"],
        ),
        (_set_type, ["Same", "Same", "Extra", "Other"]),
    ],
    ids=["delete", "toggle", "type"],
)
def test_error_is_shown_after_a_row_action_removed_its_own_widget(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    act: Callable[[_WealthPage], None],
    names: list[str],
) -> None:
    rows = [
        new_asset_row() | {"name": name, "type": AssetType.CASH.value}
        for name in ("Same", "Same", "Extra", "Other")
    ]
    (tmp_path / "state.json").write_text(json.dumps({"assets": rows}))

    def check(page: _WealthPage, client: Client) -> None:
        client.outbox.messages.clear()
        act(page)
        assert [
            data["message"]
            for _target, kind, data in client.outbox.messages
            if kind == "notify"
        ] == ["Duplicate asset name: Same"]
        assert [row["name"] for row in page.asset_rows] == names

    _run_on_page(monkeypatch, tmp_path, check)


def test_deleted_row_is_saved_while_the_remaining_inputs_are_invalid(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    state_path = tmp_path / "state.json"
    rows = [
        new_asset_row() | {"name": name} for name in ("Same", "Same", "Extra")
    ]
    state_path.write_text(json.dumps({"assets": rows}))

    def check(page: _WealthPage, _client: Client) -> None:
        _click(_in_row(page, 2, "Delete asset"))
        saved = json.loads(state_path.read_text())["assets"]
        assert [row["name"] for row in saved] == ["Same", "Same"]

    _run_on_page(monkeypatch, tmp_path, check)


def test_page_opens_again_after_the_only_row_was_deleted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps({"assets": [new_asset_row()]}))

    def delete(page: _WealthPage, _client: Client) -> None:
        _click(_in_row(page, 0, "Delete asset"))
        assert json.loads(state_path.read_text())["assets"] == []

    def reopen(page: _WealthPage, client: Client) -> None:
        assert list(page.assets_container) == []
        assert [
            data["message"]
            for _target, kind, data in client.outbox.messages
            if kind == "notify"
        ] == ["At least one asset is required"]
        page.add_asset_row()
        assert len(list(page.assets_container)) == 1
        saved = json.loads(state_path.read_text())["assets"]
        assert [row["name"] for row in saved] == ["New asset"]

    _run_on_page(monkeypatch, tmp_path, delete)
    _run_on_page(monkeypatch, tmp_path, reopen)


def test_current_value_edit_updates_the_gains_field_in_place(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    row = {"name": "A", "current_value": 1_000.0, "unrealized_gains": 800.0}
    (tmp_path / "state.json").write_text(
        json.dumps({"assets": [new_asset_row() | row]})
    )

    def check(page: _WealthPage, _client: Client) -> None:
        value = _in_row(page, 0, "Current value")
        gains = _in_row(page, 0, "Unrealized gains")
        assert isinstance(value, ui.number)
        assert isinstance(gains, ui.number)

        def enter(amount: float) -> None:
            value.value = amount
            for key, listener in value._event_listeners.items():
                if listener.type == "blur":
                    value._handle_event({"listener_id": key, "args": {}})

        enter(500)
        assert (gains.value, gains.max) == (500, 500)
        enter(2_000)
        assert (gains.value, gains.max) == (500, 2_000)
        # The same widgets are still there, so a click is not lost.
        assert _in_row(page, 0, "Current value") is value
        assert _in_row(page, 0, "Unrealized gains") is gains

    _run_on_page(monkeypatch, tmp_path, check)


@pytest.mark.parametrize(
    ("language", "text"),
    [("en", "Monthly until 85"), ("de", "Monatlich bis 85")],
)
@pytest.mark.spec("BAV-11")
def test_the_bav_option_names_the_entered_end_age(
    language: str, text: str
) -> None:
    row = new_asset_row() | {
        "type": AssetType.BAV.value,
        "bav_strategy": BAVStrategy.MONTHLY.value,
    }
    found: list[Any] = []

    async def build() -> None:
        client = Client(lambda: None, request=None)
        with client:
            refresh = _render_asset_row(
                0,
                row,
                lambda *_args: None,
                lambda *_args: None,
                make_translator(language),
                _ages,
                lambda: _no_saving,
            )
            (select,) = [
                element
                for element in client.elements.values()
                if isinstance(element, ui.select)
                and "monthly" in element.options
            ]
            found.append(select.options["monthly"])
            row["bav_payout_end_age"] = 90
            assert refresh is not None
            refresh()
            found.append(select.options["monthly"])

    asyncio.run(build())
    assert found == [text, text.replace("85", "90")]
