"""NiceGUI page composition for the wealth forecast app."""

from __future__ import annotations

import asyncio
import html
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any

import pandas as pd
from nicegui import background_tasks, events, ui

from finev.altersvorsorge import TaxSaving
from finev.cashflow import (
    SOCIAL_INSURANCE_COLUMN,
    UNINVESTED_INCOME_COLUMN,
)
from finev.cashflow import yearly_funding as _yearly_funding
from finev.cashflow import yearly_reconciliation as _yearly_reconciliation
from finev.config import get_config
from finev.forecast import (
    DEPOT_SUBSIDY_COLUMN,
    STATE_PENSION_MAX_START_AGE,
    STATE_PENSION_MIN_START_AGE,
    ExplainedForecast,
    explain_forecast,
    first_year_tax_saving,
    forecast_wealth,
)
from finev.i18n import (
    LANGUAGE_TOGGLE_LABELS as _LANGUAGE_TOGGLE_LABELS,
)
from finev.i18n import (
    available_languages as _available_languages,
)
from finev.i18n import (
    make_translator as _make_translator,
)
from finev.i18n import (
    normalize_language as _normalize_language,
)
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    FilingStatus,
    InheritanceRelationship,
    InvestmentKind,
    UserProfile,
)
from finev.pension import (
    early_retirement_penalty_fraction,
    estimate_monthly_growth_per_working_year,
    estimate_pension_at_start,
)
from finev.profile_store import (
    ProfileStore,
)
from finev.profile_store import (
    default_profile_store as _default_profile_store,
)
from finev.profile_store import (
    normalize_profile_name as _normalize_profile_name,
)
from finev.retirement import RetirementAnswers
from finev.retirement import search_answers as _search_answers
from finev.ui_cashflow import (
    PaymentView,
    SumRow,
)
from finev.ui_cashflow import (
    age_label as _age_label,
)
from finev.ui_cashflow import (
    breakdown_extras as _breakdown_extras,
)
from finev.ui_cashflow import (
    breakdown_rows as _breakdown_rows,
)
from finev.ui_cashflow import (
    funding_chart_options as _funding_chart_options,
)
from finev.ui_cashflow import (
    has_living_costs as _has_living_costs,
)
from finev.ui_cashflow import (
    payment_views as _payment_views,
)
from finev.ui_cashflow import (
    reconciliation_view as _reconciliation_view,
)
from finev.ui_config import (
    ColorScheme,
    UiConfig,
)
from finev.ui_config import (
    color_scheme_icon as _color_scheme_icon,
)
from finev.ui_config import (
    get_ui_config as _get_ui_config,
)
from finev.ui_config import (
    next_color_scheme as _next_color_scheme,
)
from finev.ui_config import (
    scheme_to_dark_mode as _scheme_to_dark_mode,
)
from finev.ui_scenario import (
    PENSION_FIELDS as _PENSION_FIELDS,
)
from finev.ui_scenario import (
    PROFILE_FIELDS as _PROFILE_FIELDS,
)
from finev.ui_scenario import (
    asset_fields as _asset_fields,
)
from finev.ui_scenario import (
    format_value as _format_scenario,
)
from finev.ui_scenario import (
    scenario_entry as _scenario_entry,
)
from finev.ui_scenario import (
    settle_scenario as _settle_scenario,
)
from finev.ui_scenario import (
    slider_range as _slider_range,
)
from finev.ui_state import (
    MIN_ANNUAL_RATE_PCT as _MIN_ANNUAL_RATE_PCT,
)
from finev.ui_state import (
    apply_type_change_defaults as _apply_type_change_defaults,
)
from finev.ui_state import (
    asset_from_row as _asset_from_row,
)
from finev.ui_state import (
    clear_cached_state as _clear_cached_state,
)
from finev.ui_state import (
    coerce_asset_field as _coerce_asset_field,
)
from finev.ui_state import (
    default_asset_rows as _default_asset_rows,
)
from finev.ui_state import (
    default_profile_state as _default_profile_state,
)
from finev.ui_state import (
    default_withdrawal_state as _default_withdrawal_state,
)
from finev.ui_state import (
    forecast_inputs as _forecast_inputs,
)
from finev.ui_state import (
    load_asset_rows as _load_asset_rows,
)
from finev.ui_state import (
    load_cached_state as _load_cached_state,
)
from finev.ui_state import load_chart_todays_money as _load_chart_todays_money
from finev.ui_state import (
    load_color_scheme as _load_color_scheme,
)
from finev.ui_state import (
    load_language as _load_language,
)
from finev.ui_state import load_log_scale as _load_log_scale
from finev.ui_state import (
    load_profile_state as _load_profile_state,
)
from finev.ui_state import (
    load_todays_money as _load_todays_money,
)
from finev.ui_state import (
    load_withdrawal_state as _load_withdrawal_state,
)
from finev.ui_state import (
    new_asset_row as _new_asset_row,
)
from finev.ui_state import (
    normalize_asset_row as _normalize_asset_row,
)
from finev.ui_state import (
    save_cached_state as _save_cached_state,
)
from finev.ui_state import (
    set_aside_cached_state as _set_aside_cached_state,
)
from finev.ui_view import (
    add_scenario_band as _add_scenario_band,
)
from finev.ui_view import (
    asset_value_columns as _asset_value_columns,
)
from finev.ui_view import bav_payout_note as _bav_payout_note
from finev.ui_view import (
    build_chart_options as _build_chart_options,
)
from finev.ui_view import (
    chart_series as _chart_series,
)
from finev.ui_view import (
    chart_tooltip as _chart_tooltip,
)
from finev.ui_view import (
    chart_y_axis as _chart_y_axis,
)
from finev.ui_view import (
    depot_contribution_hint as _depot_contribution_hint,
)
from finev.ui_view import depot_subsidy_note as _depot_subsidy_note
from finev.ui_view import (
    depot_text_values as _depot_text_values,
)
from finev.ui_view import (
    export_csv_filename as _export_csv_filename,
)
from finev.ui_view import (
    forecast_csv as _forecast_csv,
)
from finev.ui_view import (
    forecast_table_columns as _forecast_table_columns,
)
from finev.ui_view import (
    format_currency as _format_currency,
)
from finev.ui_view import (
    frame_js as _frame_js,
)
from finev.ui_view import in_todays_money as _in_todays_money
from finev.ui_view import (
    inline_logo_svg as _inline_logo_svg,
)
from finev.ui_view import (
    retirement_texts as _retirement_texts,
)
from finev.ui_view import (
    theme_css as _theme_css,
)
from finev.ui_view import (
    version_label_text as _version_label_text,
)
from finev.ui_view import (
    yearly_display_frame as _yearly_display_frame,
)
from finev.ui_view import yearly_in_todays_money as _yearly_in_todays_money
from finev.ui_view import (
    yearly_scenario_band as _yearly_scenario_band,
)
from finev.uncertainty import ForecastInputs
from finev.uncertainty import scenario_price_levels as _scenario_price_levels
from finev.uncertainty import scenario_total as _scenario_total

_logger = logging.getLogger(__name__)

#: Pause before the retirement search starts. The browser gets the new chart
#: first, and several quick edits start only one search.
_RETIREMENT_SEARCH_DELAY_S = 0.3

#: How long the warning about uninvested income stays, unless it is closed.
_WARNING_TIMEOUT_MS = 20_000

#: Messages about a moved autosave file that no browser has shown yet. The
#: request that moves the file can come from a health check or a prefetch.
_unseen_notices: list[str] = []

#: Delay (ms) before a hover tooltip appears, so a panel's help text only shows
#: when the user deliberately rests on its ``?`` icon rather than while sweeping
#: across the form. ~1.5s reads as a deliberate pause without feeling sluggish.
_TOOLTIP_DELAY_MS = 1500

#: Max width of a panel help box, in character widths (``ch``), so long help
#: text wraps to a narrow, readable column instead of a very wide row.
_HELP_MAX_WIDTH_CH = 40

#: Font size (px) for panel help text. Quasar's desktop tooltip default is 14px;
#: +2px improves readability of the longer panel read-mes.
_HELP_FONT_SIZE_PX = 16

#: CSS class marking a panel help tooltip. Quasar's tooltip position engine
#: writes its own inline ``max-width`` (95vw), which silently overrides an inline
#: style, so the width cap must come from a stylesheet rule with ``!important``.
_HELP_TIP_CLASS = "finev-help-tip"


def _help_tip_css() -> str:
    """CSS that caps panel help tooltips to a narrow, readable column.

    Returns the rule as a string; it must win over Quasar's inline
    ``max-width`` (which carries no ``!important``), hence the ``!important``.
    """
    return f".{_HELP_TIP_CLASS} {{ max-width: {_HELP_MAX_WIDTH_CH}ch !important; }}"


def _apply_tooltip_delay() -> None:
    """Apply the standard hover-show delay to every tooltip.

    NiceGUI's ``element.tooltip(...)`` and ``ui.tooltip(...)`` both instantiate
    the same Quasar ``Tooltip`` class, so a single class-level default prop
    delays every tooltip (parameter help and navbar toggles alike) without
    touching individual call sites.
    """
    ui.tooltip.default_props(add=f"delay={_TOOLTIP_DELAY_MS}")


_apply_tooltip_delay()


def _button(
    text: str = "",
    *,
    on_click: Callable[[], Any] | None = None,
    icon: str | None = None,
    variant: str = "",
) -> ui.button:
    """Create a button in the app's style (see ``static/theme.css``).

    Args:
        text: Button label; empty for an icon-only button.
        on_click: Called when the button is pressed.
        icon: Optional Material icon name.
        variant: Style variants (``primary``, ``danger``, ``quiet``,
            ``icon``), space-separated; empty for the secondary button.

    Returns:
        The button.
    """
    classes = ["fev-btn", *(f"fev-btn-{name}" for name in variant.split())]
    # ``color=None``: Quasar's color classes would override the stylesheet.
    return (
        ui.button(text, icon=icon, on_click=on_click, color=None)
        .props("no-caps unelevated")
        .classes(" ".join(classes))
    )


def _heading(text: str, level: int = 2) -> None:
    """Render a heading: a section title or, at level 3, a smaller one.

    Args:
        text: The heading text.
        level: Heading level for assistive technology; 2 or 3.
    """
    ui.label(text).classes(
        "fev-heading" if level == 2 else "fev-subheading"
    ).props(f"role=heading aria-level={level}")


def _panel_header(title: str, help_text: str, level: int = 2) -> None:
    """Render a title with a hover ``?`` help icon.

    The icon is the single help affordance for the whole panel (or the group
    below a level 3 title): resting on it reveals ``help_text`` after the
    standard tooltip delay. Using a ``ui.icon`` as the anchor keeps one tooltip
    per title instead of one per input field.

    Args:
        title: The heading text.
        help_text: The localized read-me shown when hovering the ``?`` icon.
        level: Heading level (see :func:`_heading`).
    """
    with ui.row().classes("w-full items-center gap-1 flex-nowrap"):
        _heading(title, level)
        with ui.icon("help_outline").classes(
            f"fev-muted cursor-help {'text-lg' if level == 2 else 'text-base'}"
        ):
            ui.tooltip(help_text).classes(_HELP_TIP_CLASS).style(
                f"font-size: {_HELP_FONT_SIZE_PX}px"
            )


def _commit_on_enter(
    widget: Any,
    commit: Callable[[Any], None],
) -> Any:
    """Run ``commit`` when the user finishes editing a text field.

    A live ``on_change`` handler fires on every keystroke; for an input that
    triggers a re-render this destroys and recreates the very widget being typed
    into, stealing focus -- the user is "thrown out" of the box. Wiring the
    refresh to Enter and blur instead defers it to a deliberate commit, so
    typing never moves focus. The widget's value is still synced live, so any
    other action (a button, a dropdown change) always sees the latest text.

    The DOM ``change`` event is also wired so that spinner arrow clicks (which
    do not fire ``keydown.enter`` or ``blur``) trigger an immediate refresh.
    Double-firing with ``blur`` when both events follow a focus-loss is
    harmless because committing the same value twice is idempotent.

    Args:
        widget: The NiceGUI input/number whose edits should be committed.
        commit: Called with the widget's current value on Enter or blur.

    Returns:
        The widget, so the call can be chained at the construction site.
    """
    widget.on("keydown.enter", lambda: commit(widget.value))
    widget.on("blur", lambda: commit(widget.value))
    widget.on("change", lambda: commit(widget.value))
    return widget


#: The reset button under a scenario slider, at the entered value. Quasar
#: moves the slider to any press inside it, so the events must not reach it.
_RESET_LABEL_SLOT = """
<button type="button" class="fev-slider-reset" :class="props.marker.classes"
  :style="props.marker.style" aria-label="{name}" title="{name}"
  @mousedown.stop @touchstart.stop @keydown.stop
  @click.stop="$parent.$emit('reset')">{label}</button>
"""


@contextmanager
def _params() -> Iterator[None]:
    """Lay out inputs with their sliders: input left, slider right.

    Below 560px the slider stands under its input (see
    ``static/theme.css``). Other widgets span both columns.
    """
    with ui.element("div").classes("fev-params"):
        yield


class _ScenarioSlider:
    """One scenario slider, with the scenario value above it.

    The slider moves through the positions of :func:`slider_range`, so it
    can only pick a valid scenario value. The value follows the slider
    while it is dragged; the tile saves it when the slider is released.
    """

    def __init__(self, tile: _ScenarioTile, field: str, label: str) -> None:
        self.tile = tile
        self.field = field
        self.label = label
        self.positions: tuple[float, ...] = (0.0,)
        self.preview: Any = None
        t = tile.t
        with ui.column().classes("w-full gap-0 fev-scenario"):
            self.text = ui.label().classes("text-xs fev-scenario-rate")
            name = html.escape(t("rate.slider").format(rate=label))
            self.slider = (
                ui.slider(min=0, max=1, step=1, value=0)
                .classes("w-full")
                # A change in either direction: no fill from the start.
                .props(f'aria-label="{name}" selection-color=transparent')
            )
            self.slider.add_slot(
                "marker-label",
                _RESET_LABEL_SLOT.format(
                    name=html.escape(t("rate.reset").format(rate=label)),
                    label=html.escape(t("rate.reset_label")),
                ),
            )
        self.slider.on_value_change(lambda _: self.show())
        self.slider.on("change", self._release)
        self.slider.on("reset", lambda: self.tile.pick(self.field, None))

    def _index(self) -> int:
        value = int(self.slider.value or 0)
        return min(max(value, 0), len(self.positions) - 1)

    def _release(self, event: Any) -> None:
        # The value updates are throttled, the release event is not: after a
        # fast drag or key presses ``slider.value`` can still be an old one.
        self.slider.value = event.args
        self.tile.pick(self.field, self.positions[self._index()])

    def refresh(self) -> None:
        """Set the positions and the value from the tile."""
        span = _slider_range(
            self.field, self.tile.values(), self.tile.scenario()
        )
        self.positions = span.positions
        self.preview = None
        last = max(len(span.positions) - 1, 1)
        self.slider.props["max"] = last
        # A disabled slider has nothing to reset. At an end of the track
        # the button is aligned to that end so that it is not cut off.
        edge = {0: "fev-reset-start", last: "fev-reset-end"}
        self.slider.props["marker-labels"] = (
            {}
            if span.disabled
            else {
                str(span.entered): {
                    "label": self.tile.t("rate.reset_label"),
                    "classes": edge.get(span.entered, ""),
                }
            }
        )
        self.slider.set_enabled(not span.disabled)
        self.slider.value = span.value
        self.show()

    def show(self) -> None:
        """Show the value under the thumb above the slider and in its bubble."""
        if self.slider.enabled:
            value = self.positions[self._index()]
            shown = _format_scenario(self.field, value, self.tile.currency())
            if self.preview is not None and self.field not in (
                self.tile.scenario()
            ):
                shown = self.preview
        else:
            shown = ""
        self.text.text = (
            self.tile.t("rate.scenario").format(rate=shown) if shown else ""
        )
        # On its own the thumb bubble shows the index of the position.
        self.slider.props["label"] = bool(shown)
        self.slider.props["label-value"] = shown
        self.slider.update()

    def follow_input(self, value: Any) -> None:
        """Show an input value that is being typed, while it is the value."""
        try:
            number = float(value)
        except TypeError, ValueError:
            return
        self.preview = _format_scenario(
            self.field, number, self.tile.currency()
        )
        self.show()


class _ScenarioTile:
    """The scenario sliders of one tile and its ``Reset scenario`` button.

    Args:
        name: Name of the tile, for the accessible name of the button.
        values: Returns the entered values of the tile.
        scenario: Returns the scenario values of the tile.
        save: Called with new scenario values; it stores them, calls
            :meth:`refresh`, runs the forecast and saves.
        currency: Returns the currency of the profile.
        t: Translator mapping a catalog key to its localized label.
    """

    def __init__(
        self,
        name: Callable[[], str],
        values: Callable[[], dict[str, Any]],
        scenario: Callable[[], dict[str, Any]],
        save: Callable[[dict[str, Any]], None],
        currency: Callable[[], str],
        t: Callable[[str], str],
    ) -> None:
        self.name = name
        self.values = values
        self.scenario = scenario
        self.save = save
        self.currency = currency
        self.t = t
        self.sliders: dict[str, _ScenarioSlider] = {}
        self.button: ui.button | None = None

    def slider(self, field: str, widget: Any, label: str) -> None:
        """Render the slider of an input into the cell next to it.

        Args:
            field: Field name of the input in the UI state.
            widget: The input; its typed value shows while it is the value.
            label: Label of the input, for the accessible names.

        The slider gets its positions from :meth:`refresh`, once every input
        of the tile exists.
        """
        slider = _ScenarioSlider(self, field, label)
        self.sliders[field] = slider
        widget.on_value_change(lambda e: slider.follow_input(e.value))

    def reset_button(self) -> None:
        """Render the ``Reset scenario`` button of the tile."""
        name = self.t("tile.reset_scenario_name").format(tile=self.name())
        self.button = (
            _button(
                self.t("tile.reset_scenario"),
                on_click=lambda: self.save({}),
                variant="quiet",
            )
            .classes("fev-tile-reset")
            .props(f'aria-label="{html.escape(name)}"')
        )
        self.button.set_enabled(bool(self.scenario()))

    def pick(self, field: str, value: float | None) -> None:
        """Save a slider position, or remove the value for ``None``."""
        values = self.values()
        scenario = dict(self.scenario())
        entry = (
            None if value is None else _scenario_entry(field, value, values)
        )
        if entry is None:
            scenario.pop(field, None)
        else:
            scenario[field] = entry
        self.save(_settle_scenario(self.sliders, values, scenario, keep=field))

    def settled(self) -> dict[str, Any]:
        """Return the scenario values made valid for the entered values."""
        return _settle_scenario(self.sliders, self.values(), self.scenario())

    def refresh(self) -> None:
        """Put every slider and the button on the stored values."""
        for slider in self.sliders.values():
            if not slider.slider.is_deleted:
                slider.refresh()
        if self.button is not None and not self.button.is_deleted:
            self.button.set_enabled(bool(self.scenario()))


class _RowInputs:
    """Renders the number inputs of one asset row, each with its slider.

    Args:
        index: Position of the row (passed back to the callback).
        row: The asset row data to render.
        on_field_change: Called as ``(index, field, value)`` when an input
            changes.
        tile: The scenario sliders of the row.
        t: Translator mapping a catalog key to its localized label.
    """

    def __init__(
        self,
        index: int,
        row: dict[str, Any],
        on_field_change: Callable[[int, str, Any], None],
        tile: _ScenarioTile,
        t: Callable[[str], str],
    ) -> None:
        self.index = index
        self.row = row
        self.on_field_change = on_field_change
        self.tile = tile
        self.t = t
        #: Called after every commit, for texts that depend on the row.
        self.after_commit: Callable[[], None] = lambda: None

    def number(
        self,
        field: str,
        label: str,
        decimals: int = 0,
        *,
        show_stored: bool = False,
        commit: Callable[[Any], None] | None = None,
        **options: Any,
    ) -> ui.number:
        """Render a number input and, next to it, its scenario slider.

        Args:
            field: Field name in the row.
            label: Translated label.
            decimals: Decimals shown and stored.
            show_stored: Whether the input shows the stored value after a
                commit, for an emptied input that falls back to a default.
            commit: Replaces the commit of the value to the row.
            **options: Further arguments of ``ui.number`` (limits, step,
                placeholder).

        Returns:
            The input.
        """

        def store(value: Any) -> None:
            if commit is None:
                self.on_field_change(self.index, field, value)
            else:
                commit(value)
            if show_stored:
                widget.value = self.row[field]
            self.after_commit()

        value = self.row.get(field)
        widget = _commit_on_enter(
            ui.number(
                label=label,
                value=None if value == "" else value,
                format=f"%.{decimals}f",
                precision=decimals,
                **options,
            )
            .classes("w-full")
            .props("stack-label"),
            store,
        )
        self.tile.slider(field, widget, label)
        return widget


def _render_depot_fields(
    inputs: _RowInputs,
    saver_ages: Callable[[], tuple[int, int]],
    tax_saving: Callable[[], TaxSaving],
) -> Callable[[], None]:
    """Render the inputs of an Altersvorsorgedepot row.

    Args:
        inputs: Renders the number inputs of the row.
        saver_ages: Returns the current age and the retirement age in months.
        tax_saving: Returns what a deduction from the income saves.

    Returns:
        A callable that recomputes the notes from the row and the ages.
    """
    index, row, t = inputs.index, inputs.row, inputs.t
    on_field_change = inputs.on_field_change
    texts = _depot_text_values()
    rules = get_config().avd

    def text(key: str) -> str:
        return t(key).format(**texts)

    def refresh_notes() -> None:
        asset, ages = _asset_from_row(row), saver_ages()
        note.text = _depot_subsidy_note(asset, *ages, tax_saving(), t)
        contribution_hint.text = _depot_contribution_hint(asset, *ages, t)

    def commit_switch(value: bool) -> None:
        on_field_change(index, "avd_contribute_after_retirement", value)
        refresh_notes()

    inputs.after_commit = lambda: refresh_notes()
    number = inputs.number
    lump_sum = row.get("avd_payout_option") == DepotPayoutOption.LUMP_SUM.value
    with _params():
        number("current_value", text("asset.current_value"), min=0, step=1000)
        number(
            "monthly_contribution",
            text("asset.monthly_contribution"),
            min=0,
            step=10,
        )
        number("annual_gain_rate_pct", text("asset.annual_gain"), 1, step=0.1)
        number(
            "monthly_contribution_growth_pct",
            text("asset.contribution_growth"),
            1,
            min=_MIN_ANNUAL_RATE_PCT,
            step=0.1,
        )
    ui.switch(
        t("asset.avd_contribute_after_retirement"),
        value=bool(row.get("avd_contribute_after_retirement", False)),
        on_change=lambda e: commit_switch(e.value),
    )
    contribution_hint = ui.label().classes("text-xs fev-muted")
    _panel_header(
        t("asset.avd_subsidy"), text("asset.avd_subsidy_help"), level=3
    )
    with _params():
        number("avd_children", text("asset.avd_children"), min=0, step=1)
        number(
            "avd_child_benefit_end_age",
            text("asset.avd_child_benefit_end_age"),
            min=0,
            step=1,
        )
    note = ui.label().classes("text-xs fev-muted")
    refresh_notes()
    _panel_header(
        t("asset.avd_payout"), text("asset.avd_payout_help"), level=3
    )
    ui.select(
        options={
            DepotPayoutOption.MONTHLY.value: t("asset.avd_payout_monthly"),
            DepotPayoutOption.LUMP_SUM.value: t("asset.avd_payout_lump_sum"),
        },
        value=row.get("avd_payout_option", DepotPayoutOption.MONTHLY.value),
        label=t("asset.avd_payout_option"),
        on_change=lambda e: on_field_change(
            index, "avd_payout_option", e.value
        ),
    ).classes("w-full")
    if lump_sum:
        ui.label(t("asset.avd_lump_sum_note")).classes("text-xs fev-muted")
    with _params():
        number(
            "avd_payout_start_age",
            text("asset.avd_payout_start_age"),
            min=rules.auszahlungsbeginn_min_alter,
            max=rules.auszahlungsbeginn_max_alter,
            step=1,
        )
        number(
            "avd_payout_end_age",
            text("asset.avd_payout_end_age"),
            min=rules.auszahlungsplan_ende_min_alter,
            step=1,
        )
        if lump_sum:
            number(
                "avd_lump_sum_ratio_pct",
                text("asset.avd_lump_sum_ratio"),
                min=0,
                max=rules.teilkapitalauszahlung_max_anteil * 100,
                step=5,
            )
    return refresh_notes


def _render_part_time_income_fields(inputs: _RowInputs) -> None:
    """Render the inputs of a part-time income row.

    Args:
        inputs: Renders the number inputs of the row.
    """
    t = inputs.t
    with _params():
        # The income has cents, because one that was saved after taxes loads
        # as the exact gross amount.
        for field, decimals, step in (
            ("job_start_age", 0, 1),
            ("job_end_age", 0, 1),
            ("job_gross_monthly_income", 2, 50),
        ):
            inputs.number(
                field,
                t(f"asset.{field}"),
                decimals,
                show_stored=True,
                min=0,
                step=step,
            )


def _render_asset_row(
    index: int,
    row: dict[str, Any],
    on_field_change: Callable[[int, str, Any], None],
    on_remove: Callable[[int], None],
    t: Callable[[str], str],
    saver_ages: Callable[[], tuple[int, int]],
    tax_saving: Callable[[], TaxSaving],
    currency: Callable[[], str] = lambda: "EUR",
    tiles: list[_ScenarioTile] | None = None,
) -> Callable[[], None] | None:
    """Render the widgets for one asset row into the current container.

    Args:
        index: Position of the row (passed back to the callbacks).
        row: The asset row data to render.
        on_field_change: Called as ``(index, field, value)`` when an input
            changes; ``scenario`` is the field of the scenario values.
        on_remove: Called as ``(index,)`` when the delete button is pressed.
        t: Translator mapping a catalog key to its localized label.
        saver_ages: Returns the current age and the retirement age in months.
        tax_saving: Returns what a deduction from the income saves.
        currency: Returns the currency of the profile.
        tiles: Gets the scenario sliders of the row, so that the page can
            refresh them in place.

    Returns:
        A callable that refreshes the row texts depending on those ages, or
        ``None`` when the row has none.
    """
    tile = _ScenarioTile(
        lambda: str(row.get("name") or ""),
        lambda: row,
        lambda: row.get("scenario") or {},
        lambda scenario: on_field_change(index, "scenario", scenario),
        currency,
        t,
    )
    if tiles is not None:
        tiles.append(tile)
    inputs = _RowInputs(index, row, on_field_change, tile, t)
    number = inputs.number
    refresh: Callable[[], None] | None = None
    with ui.column().classes("w-full gap-1 fev-asset"):
        with ui.row().classes("w-full gap-2 items-center"):
            asset_type = AssetType(str(row.get("type")))
            # Active toggle (hide/show) for what-if scenarios
            active = bool(row.get("active", True))
            _button(
                icon="visibility" if active else "visibility_off",
                on_click=lambda: on_field_change(index, "active", not active),
                variant="icon quiet",
            ).classes("fev-accent" if active else "fev-muted").props(
                f'aria-label="{t("asset.include")}" '
                f"aria-pressed={str(active).lower()}"
            )
            _commit_on_enter(
                ui.input(
                    label=t("asset.name"),
                    value=row["name"],
                ).classes("flex-1"),
                lambda value: on_field_change(index, "name", value),
            )
            ui.select(
                options={item.value: item.value for item in AssetType}
                | {
                    AssetType.PART_TIME_INCOME.value: t(
                        "asset.type_part_time_income"
                    )
                },
                value=row["type"],
                label=t("asset.type"),
                on_change=lambda e, i=index: on_field_change(
                    index, "type", e.value
                ),
            ).classes(
                "w-32 sm:w-44"
                if asset_type
                in (AssetType.ALTERSVORSORGEDEPOT, AssetType.PART_TIME_INCOME)
                else "w-28"
            )
            _button(
                icon="delete",
                on_click=lambda: on_remove(index),
                variant="icon danger quiet",
            ).props(f'aria-label="{t("asset.delete")}"')
        if asset_type == AssetType.INHERITANCE:
            _inheritance_relationship_labels = {
                InheritanceRelationship.EHEGATTE.value: t(
                    "inheritance.rel.ehegatte"
                ),
                InheritanceRelationship.KIND.value: t("inheritance.rel.kind"),
                InheritanceRelationship.ENKEL.value: t(
                    "inheritance.rel.enkel"
                ),
                InheritanceRelationship.ELTERNTEIL.value: t(
                    "inheritance.rel.elternteil"
                ),
                InheritanceRelationship.KLASSE_II.value: t(
                    "inheritance.rel.klasse_ii"
                ),
                InheritanceRelationship.KLASSE_III.value: t(
                    "inheritance.rel.klasse_iii"
                ),
            }
            with _params():
                number(
                    "inheritance_gross_amount",
                    t("asset.gross_amount"),
                    min=0,
                    step=10000,
                )
                number(
                    "inheritance_age",
                    t("asset.age_at_receipt"),
                    min=0,
                    step=1,
                )
            ui.select(
                options=_inheritance_relationship_labels,
                value=row.get(
                    "inheritance_relationship",
                    InheritanceRelationship.KIND.value,
                ),
                label=t("asset.relationship"),
                on_change=lambda e, i=index: on_field_change(
                    i,
                    "inheritance_relationship",
                    e.value,
                ),
            ).classes("w-full")
        elif asset_type == AssetType.INVESTMENT:
            investment_kind = str(
                row.get("investment_kind", InvestmentKind.ONE_TIME.value)
            )
            ui.select(
                options={
                    InvestmentKind.ONE_TIME.value: t(
                        "asset.investment_one_time"
                    ),
                    InvestmentKind.LONG_TERM.value: t(
                        "asset.investment_long_term"
                    ),
                },
                value=investment_kind,
                label=t("asset.investment_kind"),
                on_change=lambda e, i=index: on_field_change(
                    i,
                    "investment_kind",
                    e.value,
                ),
            ).classes("w-full")
            with _params():
                number(
                    "investment_amount",
                    t("asset.investment_amount"),
                    min=0,
                    step=1000,
                )
                number(
                    "investment_age",
                    t("asset.investment_age"),
                    min=0,
                    step=1,
                )
                if investment_kind == InvestmentKind.LONG_TERM.value:
                    number(
                        "investment_interest_rate_pct",
                        t("asset.investment_interest"),
                        1,
                        min=0,
                        step=0.1,
                    )
                    number(
                        "investment_monthly_payment",
                        t("asset.investment_monthly_payment"),
                        min=0,
                        step=50,
                    )
        elif asset_type == AssetType.ALTERSVORSORGEDEPOT:
            refresh = _render_depot_fields(inputs, saver_ages, tax_saving)
        elif asset_type == AssetType.PART_TIME_INCOME:
            _render_part_time_income_fields(inputs)
        elif asset_type == AssetType.VBL_KLASSIK:
            input_mode = str(row.get("vbl_input_mode", "points"))
            ui.select(
                options={
                    "points": t("asset.vbl_points_option"),
                    "euro": t("asset.vbl_euro_option"),
                },
                value=input_mode,
                label=t("asset.vbl_input"),
                on_change=lambda e, i=index: on_field_change(
                    i,
                    "vbl_input_mode",
                    e.value,
                ),
            ).classes("w-full")
            with _params():
                if input_mode == "euro":
                    number(
                        "vbl_monthly_pension",
                        t("asset.vbl_monthly_pension"),
                        min=0,
                        step=50,
                    )
                else:
                    number(
                        "vbl_points",
                        t("asset.vbl_points_label"),
                        1,
                        min=0,
                        step=1,
                    )
            ui.checkbox(
                t("asset.vbl_still_working"),
                value=bool(row.get("vbl_still_working", False)),
                on_change=lambda e, i=index: on_field_change(
                    i,
                    "vbl_still_working",
                    e.value,
                ),
            )
            with _params():
                number(
                    "vbl_start_age",
                    t("asset.vbl_start_age"),
                    min=0,
                    step=1,
                )
        else:
            _render_balance_fields(inputs, asset_type)
            if asset_type == AssetType.BAV:
                refresh = _render_bav_payout_fields(inputs, saver_ages)
        with ui.row().classes("w-full justify-end"):
            tile.reset_button()
    tile.refresh()
    return refresh


def _render_balance_fields(inputs: _RowInputs, asset_type: AssetType) -> None:
    """Render the inputs of an ETF, Cash or bAV row.

    Args:
        inputs: Renders the number inputs of the row.
        asset_type: The type of the row.
    """
    index, row, t = inputs.index, inputs.row, inputs.t
    on_field_change = inputs.on_field_change
    number = inputs.number

    def commit_current_value(value: Any) -> None:
        on_field_change(index, "current_value", value)
        if gains is None:
            return
        # Update in place: rebuilding the rows here would lose a click
        # on a row button that ended this edit.
        gains.max = float(row["current_value"] or 0)
        gains.value = row["unrealized_gains"]

    with _params():
        number(
            "current_value",
            t("asset.current_value"),
            commit=commit_current_value,
            min=0,
            step=10000,
        )
        # The whole payout of a bAV is taxed, so its gains do not matter.
        gains = (
            None
            if asset_type == AssetType.BAV
            else number(
                "unrealized_gains",
                t("asset.unrealized_gains"),
                min=0,
                max=float(row.get("current_value") or 0),
                step=10000,
            )
        )
        number("annual_gain_rate_pct", t("asset.annual_gain"), 1, step=0.1)
        number(
            "monthly_contribution",
            t("asset.monthly_contribution"),
            min=0,
            step=50,
        )
        number(
            "monthly_contribution_growth_pct",
            t("asset.contribution_growth"),
            1,
            min=_MIN_ANNUAL_RATE_PCT,
            step=0.1,
        )
    if asset_type == AssetType.CASH:
        ui.checkbox(
            t("asset.notgroschen"),
            value=bool(row.get("notgroschen", False)),
            on_change=lambda e, i=index: on_field_change(
                i,
                "notgroschen",
                e.value,
            ),
        )
        if row.get("notgroschen", False):
            with _params():
                number(
                    "notgroschen_target",
                    t("asset.notgroschen_target"),
                    min=0,
                    step=1000,
                )
            ui.label(t("asset.notgroschen_note")).classes("text-xs fev-muted")
            ui.checkbox(
                t("asset.notgroschen_keep_inflation"),
                value=bool(row.get("notgroschen_keep_inflation", False)),
                on_change=lambda e, i=index: on_field_change(
                    i,
                    "notgroschen_keep_inflation",
                    e.value,
                ),
            )
        if row.get("notgroschen", False) and row.get(
            "notgroschen_keep_inflation", False
        ):
            with _params():
                number(
                    "notgroschen_inflation_rate_pct",
                    t("asset.notgroschen_inflation"),
                    1,
                    min=0,
                    step=0.1,
                )


def _render_bav_payout_fields(
    inputs: _RowInputs,
    saver_ages: Callable[[], tuple[int, int]],
) -> Callable[[], None]:
    """Render the payout of a bAV row, with the fields of its option only.

    Args:
        inputs: Renders the number inputs of the row.
        saver_ages: Returns the current age and the retirement age in months.

    Returns:
        A callable that recomputes the note and the option with the end age.
    """
    index, row, t = inputs.index, inputs.row, inputs.t

    def options() -> dict[str, str]:
        return {
            BAVStrategy.MONTHLY.value: t("asset.bav_monthly").format(
                end=row["bav_payout_end_age"]
            ),
            BAVStrategy.LUMP_SUM.value: t("asset.bav_lump_sum"),
        }

    def refresh() -> None:
        note.text = _bav_payout_note(_asset_from_row(row), saver_ages()[0], t)
        note.set_visibility(bool(note.text))
        select.set_options(options())

    inputs.after_commit = refresh
    _panel_header(
        t("asset.bav_payout"),
        t("asset.bav_payout_help"),
        level=3,
    )
    select = ui.select(
        options=options(),
        value=row["bav_strategy"],
        label=t("asset.bav_payout_option"),
        on_change=lambda e: inputs.on_field_change(
            index, "bav_strategy", e.value
        ),
    ).classes("w-full")
    with _params():
        inputs.number(
            "bav_retirement_age", t("asset.bav_retirement_age"), min=0, step=1
        )
        if row["bav_strategy"] == BAVStrategy.MONTHLY.value:
            inputs.number(
                "bav_payout_end_age",
                t("asset.bav_payout_end_age"),
                show_stored=True,
                min=0,
                step=1,
            )
    note = ui.label().classes("text-xs fev-muted")
    refresh()
    return refresh


def _parse_inputs(
    state: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Parse a stored state completely, before anything on the page changes.

    Args:
        state: The stored state, or ``None`` for the default inputs.

    Returns:
        The asset rows, the profile values and the withdrawal values.

    Raises:
        ValueError: If any stored value has the wrong type.
    """
    return (
        _load_asset_rows(state),
        _load_profile_state(state),
        _load_withdrawal_state(state),
    )


def _sum_table(rows: list[SumRow]) -> None:
    """Render the lines of a calculation, amounts right-aligned."""
    with ui.element("table").classes("fev-sum"), ui.element("tbody"):
        for row in rows:
            with ui.element("tr").classes(f"fev-sum-{row.kind}"):
                for text in (row.label, row.amount):
                    with ui.element("td"):
                        ui.label(text)


class _CashflowPanel:
    """Who pays for the living costs: the chart and one year in detail.

    Only shows what :mod:`finev.cashflow` adds up. The panel keeps the
    cashflows of the last forecast, so the switch and the choice of a
    year need no new forecast.
    """

    def __init__(
        self,
        translate: Callable[[str], str],
        todays_money: bool,
        save: Callable[[], None],
    ) -> None:
        """Create the panel without widgets (see :meth:`build`).

        Args:
            translate: Translator mapping a catalog key to its text.
            todays_money: Whether to start in today's money.
            save: Saves the state after the switch was used.
        """
        self.t = translate
        self.todays_money = todays_money
        self._save = save
        self._explained: ExplainedForecast | None = None
        self._funding: pd.DataFrame | None = None
        self._reconciliation: pd.DataFrame | None = None
        self._currency = ""

    def build(self) -> None:
        """Render the chart and its switch, still without content."""
        _panel_header(self.t("cashflow.title"), self.t("cashflow.help"))
        self.switch = ui.switch(
            self.t("cashflow.todays_money"),
            value=self.todays_money,
            on_change=lambda e: self.set_todays_money(e.value),
        ).props("dense")
        self.empty_note = ui.label().classes("text-sm fev-muted")
        self.chart = ui.echart(
            {
                "legend": {},
                "xAxis": {"type": "category", "data": []},
                "yAxis": {"type": "value"},
                "series": [],
            },
            on_point_click=self._choose_bar,
        ).classes("fev-chart w-full h-[360px] shrink-0")

    def build_details(self) -> None:
        """Render the year in detail, still without content."""
        title = self.t("cashflow.year")
        _heading(title)
        # Ties the card to the chart above it; hidden together with it.
        self.year_note = ui.label(self.t("cashflow.year_note")).classes(
            "fev-note"
        )
        # The heading is the visible label of the select box.
        self.year = (
            ui.select({}, on_change=lambda _: self._show_year())
            .classes("w-full max-w-xs")
            .props("dense")
            .props(f'aria-label="{title}"')
        )
        self.details = ui.element("div").classes("fev-sums")

    def set_todays_money(self, todays_money: bool) -> None:
        """Switch between today's money and the money of each year."""
        self.todays_money = todays_money
        if self._explained is not None:
            self.show(self._explained, self._currency)
        self._save()

    def show(self, explained: ExplainedForecast, currency: str) -> None:
        """Show a new forecast and keep the chosen year if it still exists.

        Args:
            explained: The forecast with its cashflows and payments.
            currency: Currency of the amounts.
        """
        self._explained, self._currency = explained, currency
        cashflow = explained.cashflow
        self._funding = funding = _yearly_funding(
            cashflow, todays_money=self.todays_money
        )
        self._reconciliation = _yearly_reconciliation(cashflow)

        has_costs = _has_living_costs(funding)
        self.chart.set_visibility(has_costs)
        self.empty_note.set_visibility(not has_costs)
        self.year_note.set_visibility(has_costs)
        if has_costs:
            self.chart.options.clear()
            self.chart.options.update(
                _funding_chart_options(funding, currency, self.t)
            )
            self.chart.update()
        else:
            self.empty_note.text = self.t(
                "cashflow.no_retirement"
                if funding.empty
                else "cashflow.no_target"
            )

        months = self._reconciliation["months"]
        years = {
            int(age): _age_label(int(age), int(count), self.t)
            for age, count in zip(months.index.tolist(), months, strict=True)
        }
        chosen = self.year.value
        if chosen not in years:
            chosen = next(iter(funding.index), next(iter(years)))
        self.year.set_options(years, value=int(chosen))
        self._show_year()

    def _choose_bar(
        self, event: events.EChartPointClickEventArguments
    ) -> None:
        """Show the year whose bar was clicked."""
        assert self._funding is not None  # there is a bar to click
        self.year.value = int(self._funding.index[event.data_index])

    def _show_year(self) -> None:
        """Show the calculation and the check of the chosen year."""
        explained = self._explained
        funding, reconciliation = self._funding, self._reconciliation
        if explained is None or funding is None or reconciliation is None:
            return
        age = self.year.value
        if age not in reconciliation.index:
            return
        months = explained.cashflow.groupby("age_years")["age_months"]
        last_month = int(months.last()[age])
        check = _reconciliation_view(
            reconciliation, age, last_month, self._currency, self.t
        )
        rows = _breakdown_rows(funding, age, self._currency, self.t)
        extras = _breakdown_extras(funding, age, self._currency, self.t)
        payments = _payment_views(
            explained.payments, age, self._currency, self.t
        )
        self.details.clear()
        with self.details:
            with ui.element("div").classes("fev-cashflow-breakdown"):
                _heading(self.t("cashflow.breakdown"), level=3)
                if rows:
                    ui.label(
                        self.t(
                            "cashflow.breakdown_real"
                            if self.todays_money
                            else "cashflow.breakdown_nominal"
                        )
                    ).classes("fev-note")
                    _sum_table(rows)
                else:
                    ui.label(self.t("cashflow.not_retired")).classes(
                        "text-sm fev-muted"
                    )
                if extras:
                    ui.label(self.t("cashflow.extras")).classes(
                        "fev-note mt-3"
                    )
                    _sum_table(extras)
                self._show_payments(payments)
            with ui.element("div").classes("fev-cashflow-check"):
                _heading(self.t("cashflow.reconciliation"), level=3)
                ui.label(self.t("cashflow.reconciliation_note")).classes(
                    "fev-note"
                )
                _sum_table(check.rows)
                ui.label(check.check).classes(
                    "fev-check mt-1 "
                    + ("fev-check-ok" if check.ok else "fev-check-failed")
                )

    def _show_payments(self, payments: list[PaymentView]) -> None:
        """Show each one-time payment of the chosen year, if there is one."""
        if not payments:
            return
        with ui.element("div").classes("fev-cashflow-payments"):
            _heading(self.t("cashflow.one_time"), level=3)
            ui.label(self.t("cashflow.one_time_note")).classes("fev-note")
            for payment in payments:
                ui.label(payment.name).classes("text-sm font-bold mt-2")
                _sum_table(payment.rows)
                if payment.note:
                    ui.label(payment.note).classes("fev-note")


class _WealthPage:
    """Stateful controller for the wealth forecast page.

    Holds the editable state and the NiceGUI widget references and binds the
    event handlers as methods. The handlers can be unit-tested by constructing
    the controller and calling them directly; the widget tree is only needed by
    :meth:`build`, :meth:`render_asset_rows` and :meth:`run_forecast`.
    """

    # Widget references, assigned in build().
    current_age_years: ui.number
    current_age_months: ui.number
    retirement_age: ui.number
    end_age: ui.number
    currency: ui.input
    average_inflation_rate: ui.number
    debt_interest_rate: ui.number
    withdrawal_input: ui.number
    filing_status: ui.select
    partner_income: ui.number
    _partner_inputs: ui.element
    has_children: ui.checkbox
    annual_income: ui.number
    annual_salary_growth: ui.number
    state_pension_current_monthly_amount: ui.number
    state_pension_growth_display: ui.label
    state_pension_penalty_display: ui.label
    state_pension_achieved_display: ui.label
    state_pension_start_age: ui.number
    state_pension_adjustment_rate: ui.number
    profile_tile: _ScenarioTile
    pension_tile: _ScenarioTile
    assets_container: ui.column
    _assets_slot: ui.element
    summary_label: ui.label
    retirement_age_answer: ui.label
    retirement_age_note: ui.label
    max_withdrawal_caption: ui.label
    max_withdrawal_answer: ui.label
    max_withdrawal_scenario: ui.label
    retirement_age_scenario: ui.label
    retirement_scenario_note: ui.label
    chart: ui.echart
    table: ui.table
    profile_name_input: ui.input
    profile_select: ui.select
    file_dialog: ui.dialog
    about_dialog: ui.dialog
    dark_mode: ui.dark_mode
    menu_button: ui.button
    color_scheme_button: ui.button
    language_toggle: ui.toggle
    log_scale_toggle: ui.switch
    chart_todays_money_toggle: ui.switch
    cashflow_panel: _CashflowPanel

    def __init__(self) -> None:
        self.state_error: str | None = None
        cached_state: dict[str, Any] | None = None
        #: Whether autosave must leave the file alone for the whole session.
        self.cache_protected = False
        load_error: Exception | None = None
        try:
            cached_state = _load_cached_state()
            inputs = _parse_inputs(cached_state)
        except (OSError, ValueError, RecursionError) as error:
            _logger.exception("Failed to load the autosaved inputs")
            load_error = error
            inputs = _parse_inputs(None)
        self.asset_rows, self.profile_state, self.withdrawal_state = inputs
        #: Scenario values of the profile and of the state pension tile.
        self.profile_scenario: dict[str, Any] = dict(
            self.profile_state["scenario"]
        )
        self.pension_scenario: dict[str, Any] = dict(
            self.withdrawal_state["scenario"]
        )
        #: Scenario sliders of the asset rows, by row.
        self._row_tiles: list[_ScenarioTile] = []
        self.language = _load_language(cached_state)
        self.t = _make_translator(self.language)
        if load_error is not None:
            self.state_error = self._protect_cache(load_error)
        self.default_profile_state = _default_profile_state()
        self.default_withdrawal_state = _default_withdrawal_state()
        self.suppress_cache_save = False
        self.profile_store: ProfileStore = _default_profile_store()
        self.ui_config: UiConfig = _get_ui_config()
        self.color_scheme: ColorScheme = _load_color_scheme(
            cached_state, self.ui_config.color_scheme
        )
        self.log_scale: bool = _load_log_scale(cached_state)
        self.todays_money: bool = _load_todays_money(cached_state)
        self.chart_todays_money: bool = _load_chart_todays_money(cached_state)
        #: Whether the last forecast had income without an asset for it.
        self._had_uninvested_income = False
        self._age_dependent_notes: list[Callable[[], None]] = []
        self._retirement_search: asyncio.Task[None] | None = None
        #: The last answers and the inputs they belong to.
        self._retirement_answers: (
            tuple[ForecastInputs, RetirementAnswers] | None
        ) = None

    def _protect_cache(self, load_error: Exception) -> str | None:
        """Make sure autosave cannot replace a file that did not load.

        Damaged content is moved to a file of its own. A file that cannot be
        read or moved stays in place, and autosave stays off for this page.

        Args:
            load_error: Why the file could not be loaded.

        Returns:
            The message for this page, or ``None`` if the message waits in
            ``_unseen_notices`` for a connected page.
        """
        if isinstance(load_error, OSError):
            self.cache_protected = True
            message = self.t("notify.cache_unreadable")
            return (
                f"{message.format(error=load_error)} "
                f"{self.t('notify.autosave_off')}"
            )
        message = self.t("notify.load_cache_fail").format(error=load_error)
        try:
            path = _set_aside_cached_state()
        except OSError as error:
            _logger.exception("Failed to keep the damaged autosave file")
            self.cache_protected = True
            kept = self.t("notify.cache_not_kept").format(error=error)
            return f"{message} {kept} {self.t('notify.autosave_off')}"
        kept = self.t("notify.cache_kept").format(path=path)
        _unseen_notices.append(f"{message} {kept}")
        return None

    def _show_load_notices(self) -> None:
        """Show what went wrong while loading, until the user closes it."""
        notices = list(_unseen_notices)
        if notices:
            ui.context.client.on_connect(lambda: _unseen_notices.clear())
        if self.state_error:
            notices.append(self.state_error)
        for notice in notices:
            ui.notify(
                notice,
                type="negative",
                multi_line=True,
                timeout=0,
                # Not ``close_button``, which is unreadable on red.
                actions=[{"label": self.t("about.close"), "color": "white"}],
            )

    def _save_state(self, error_key: str = "notify.save_cache_fail") -> None:
        """Autosave the current inputs, unless autosave is off.

        Args:
            error_key: Catalog key of the message for a failed save.
        """
        if self.suppress_cache_save or self.cache_protected:
            return
        try:
            _save_cached_state(self._state_snapshot())
        except (OSError, ValueError) as error:
            ui.notify(self.t(error_key).format(error=error), type="negative")

    @contextmanager
    def _autosave_paused(self) -> Iterator[None]:
        """Pause autosave for a block, and resume it even if the block fails."""
        self.suppress_cache_save = True
        try:
            yield
        finally:
            self.suppress_cache_save = False

    # ── Forecast runs ───────────────────────
    def run_immediate(self) -> None:
        """Re-run the forecast now.

        Text inputs commit on Enter/blur (see :func:`_commit_on_enter`) and
        other controls fire discrete events, so every refresh is a deliberate,
        one-off action — there is nothing to debounce.
        """
        # An event handler runs in the slot of its widget. Rebuilding the rows
        # deletes that slot, so report errors from one that still exists.
        with self.assets_container:
            self.run_forecast()

    def _commit_profile_edit(self, _value: Any) -> None:
        """Re-run the forecast when a profile/withdrawal text field commits.

        The committed value is already synced onto the bound widget, and
        :meth:`run_forecast` reads every widget, so the value argument exists
        only to satisfy the :func:`_commit_on_enter` callback signature.
        """
        # Refresh in place: rebuilding the rows here would take the focus from
        # a row field the user has just clicked into.
        for refresh in self._age_dependent_notes:
            refresh()
        self._settle_tile_scenarios()
        for tile in self._row_tiles:
            tile.refresh()
        self.run_immediate()

    def _settle_tile_scenarios(self) -> None:
        """Make the scenario values of the profile tiles valid again."""
        self.profile_scenario = self.profile_tile.settled()
        self.pension_scenario = self.pension_tile.settled()
        self.profile_tile.refresh()
        self.pension_tile.refresh()

    def _save_profile_scenario(self, scenario: dict[str, Any]) -> None:
        """Store the scenario values of the profile tile and rerun."""
        self.profile_scenario = scenario
        self.profile_tile.refresh()
        self.run_immediate()

    def _save_pension_scenario(self, scenario: dict[str, Any]) -> None:
        """Store the scenario values of the state pension tile and rerun."""
        self.pension_scenario = scenario
        self.pension_tile.refresh()
        self.run_immediate()

    def _profile_tile_values(self) -> dict[str, Any]:
        """Return the entered values of the profile tile."""
        return {
            **self._profile_values(),
            "monthly_withdrawal": float(self.withdrawal_input.value or 0),
        }

    def _pension_tile_values(self) -> dict[str, Any]:
        """Return the entered values of the state pension tile."""
        return {**self._withdrawal_values(), **self._profile_values()}

    def _saver_ages(self) -> tuple[int, int]:
        """Return the entered current age and retirement age in months."""
        return (
            int(self.current_age_years.value or 0) * 12
            + int(self.current_age_months.value or 0),
            int(self.retirement_age.value or 0) * 12,
        )

    def _tax_saving(self) -> TaxSaving:
        """Return what a deduction saves with the entered salary."""
        profile, _, plan = _forecast_inputs(
            [], self._profile_values(), self._withdrawal_values()
        )
        return first_year_tax_saving(profile, plan.state_pension)

    # ── Asset-row handlers ────────────────────
    def update_asset_row(self, index: int, field: str, value: Any) -> None:
        """Update a field on a specific asset row.

        Args:
            index: Row index to update.
            field: Field name to update.
            value: New field value.
        """
        current_row = self.asset_rows[index]
        if field == "type":
            _apply_type_change_defaults(current_row, AssetType(str(value)))
        value = _coerce_asset_field(current_row, field, value)
        if field == "current_value":
            unrealized_gains = float(current_row.get("unrealized_gains") or 0)
            current_row["unrealized_gains"] = min(
                unrealized_gains, float(value or 0)
            )
        current_row[field] = value
        current_row["scenario"] = _settle_scenario(
            _asset_fields(current_row),
            current_row,
            current_row.get("scenario") or {},
            keep=None if field == "scenario" else field,
        )
        if index < len(self._row_tiles):
            self._row_tiles[index].refresh()
        if field in {
            "type",
            "bav_strategy",
            "active",
            "avd_payout_option",
            "inheritance_relationship",
            "investment_kind",
            "notgroschen",
            "notgroschen_keep_inflation",
            "vbl_input_mode",
            "vbl_still_working",
        }:
            self.render_asset_rows()
            self.run_immediate()
            return
        self.run_immediate()

    def remove_asset_row(self, index: int) -> None:
        """Remove an asset row from the list and save the removal.

        The forecast saves only valid inputs, so without the explicit save a
        deleted row would return on reload while another input is invalid.
        """
        self.asset_rows.pop(index)
        self._save_state()
        self.render_asset_rows()
        self.run_immediate()

    def add_asset_row(self) -> None:
        """Append a new blank asset row."""
        self.asset_rows.append(_new_asset_row())
        self.render_asset_rows()
        self.run_immediate()

    def _apply_state_to_widgets(
        self, profile: dict[str, Any], withdrawal: dict[str, Any]
    ) -> None:
        """Push profile/withdrawal values onto the bound input widgets.

        Shared by :meth:`reset_state` and :meth:`load_profile`; it only writes
        widget values and leaves caching, re-rendering, and re-running to the
        caller.

        Args:
            profile: Profile state dict (as produced by ``load_profile_state``).
            withdrawal: Withdrawal state dict (as produced by
                ``load_withdrawal_state``).
        """
        self.current_age_years.value = profile["current_age_years"]
        self.current_age_years.update()
        self.current_age_months.value = profile["current_age_months"]
        self.current_age_months.update()
        self.retirement_age.value = profile["retirement_age"]
        self.retirement_age.update()
        self.end_age.value = profile["end_age"]
        self.end_age.update()
        self.currency.value = profile["currency"]
        self.currency.update()
        self.average_inflation_rate.value = profile[
            "average_inflation_rate_pct"
        ]
        self.average_inflation_rate.update()
        self.debt_interest_rate.value = profile["debt_interest_rate_pct"]
        self.debt_interest_rate.update()
        self.filing_status.value = profile["filing_status"]
        self.partner_income.value = profile["partner_income"]
        self.has_children.value = profile["has_children"]
        self.annual_income.value = profile["annual_income"]
        self.annual_income.update()
        self.annual_salary_growth.value = profile["annual_salary_growth_pct"]
        self.annual_salary_growth.update()
        self.withdrawal_input.value = withdrawal["monthly_withdrawal"]
        self.withdrawal_input.update()
        self.state_pension_current_monthly_amount.value = withdrawal[
            "state_pension_current_monthly_amount"
        ]
        self.state_pension_current_monthly_amount.update()
        self.state_pension_growth_display.text = _format_currency(
            withdrawal["state_pension_growth_per_working_year"],
            profile["currency"],
        ) + self.t("common.pm_suffix")
        self.state_pension_growth_display.update()
        self.state_pension_penalty_display.text = ""
        self.state_pension_penalty_display.update()
        self.state_pension_achieved_display.text = ""
        self.state_pension_achieved_display.update()
        self.state_pension_start_age.value = withdrawal[
            "state_pension_start_age"
        ]
        self.state_pension_start_age.update()
        self.state_pension_adjustment_rate.value = withdrawal[
            "state_pension_adjustment_rate_pct"
        ]
        self.state_pension_adjustment_rate.update()
        self.profile_scenario = dict(profile["scenario"])
        self.pension_scenario = dict(withdrawal["scenario"])
        self.profile_tile.refresh()
        self.pension_tile.refresh()

    def _show_inputs(
        self,
        rows: list[dict[str, Any]],
        profile: dict[str, Any],
        withdrawal: dict[str, Any],
    ) -> None:
        """Replace all inputs on the page by the given values."""
        self.asset_rows[:] = rows
        self._apply_state_to_widgets(profile, withdrawal)
        self.render_asset_rows()

    def reset_state(self) -> None:
        """Reset UI values to defaults and clear cached state."""
        with self._autosave_paused():
            self._show_inputs(
                _default_asset_rows(),
                self.default_profile_state,
                self.default_withdrawal_state,
            )
            self.run_immediate()
        if self.cache_protected:
            return
        try:
            _clear_cached_state()
        except OSError as error:
            ui.notify(
                self.t("notify.clear_cache_fail").format(error=error),
                type="negative",
            )

    # ── Settings profiles ─────────────────────
    def _refresh_profile_options(self, select: str | None = None) -> None:
        """Reload the profile dropdown from the store.

        Args:
            select: Profile to select after refreshing; if ``None``, the current
                selection is kept when it still exists, else cleared.
        """
        names = self.profile_store.list_profiles()
        self.profile_select.options = names
        if select is not None:
            self.profile_select.value = select
        elif self.profile_select.value not in names:
            self.profile_select.value = None
        self.profile_select.update()

    def save_profile(self) -> None:
        """Persist the current settings under the entered profile name."""
        try:
            name = _normalize_profile_name(self.profile_name_input.value or "")
        except ValueError as error:
            ui.notify(str(error), type="warning")
            return
        try:
            self.profile_store.save_profile(name, self._state_snapshot())
        except (OSError, ValueError) as error:
            ui.notify(
                self.t("notify.save_profile_fail").format(error=error),
                type="negative",
            )
            return
        self._refresh_profile_options(select=name)
        ui.notify(
            self.t("notify.save_profile_ok").format(name=name), type="positive"
        )

    def load_profile(self) -> None:
        """Load the selected profile's settings into the UI.

        The whole file is parsed before any input changes, and the previous
        inputs come back if showing the new ones fails.
        """
        name = self.profile_select.value
        if not name:
            ui.notify(self.t("notify.select_to_load"), type="warning")
            return
        try:
            inputs = _parse_inputs(self.profile_store.load_profile(name))
            # Not validated: whatever the page shows now must come back.
            snapshot = self._state_snapshot()
            previous = (
                [dict(row) for row in self.asset_rows],
                snapshot["profile"],
                snapshot["withdrawal"],
            )
            with self._autosave_paused():
                try:
                    self._show_inputs(*inputs)
                except Exception:
                    self._show_inputs(*previous)
                    raise
        except (OSError, ValueError, OverflowError, RuntimeError) as error:
            # RuntimeError covers RecursionError (deeply nested JSON) and
            # errors of NiceGUI while it shows the inputs.
            _logger.exception("Failed to load a settings profile")
            ui.notify(
                self.t("notify.load_profile_fail").format(
                    name=name, error=error
                ),
                type="negative",
            )
            return
        self.run_immediate()
        ui.notify(
            self.t("notify.load_profile_ok").format(name=name),
            type="positive",
        )

    def delete_profile(self) -> None:
        """Delete the selected profile."""
        name = self.profile_select.value
        if not name:
            ui.notify(self.t("notify.select_to_delete"), type="warning")
            return
        try:
            self.profile_store.delete_profile(name)
        except OSError as error:
            ui.notify(
                self.t("notify.delete_profile_fail").format(
                    name=name, error=error
                ),
                type="negative",
            )
            return
        self._refresh_profile_options()
        ui.notify(
            self.t("notify.delete_profile_ok").format(name=name),
            type="positive",
        )

    # ── Navbar and dialogs ─────────────────────
    def open_file_dialog(self) -> None:
        """Open the File window, refreshing the saved-profiles list first."""
        self._refresh_profile_options()
        self.file_dialog.open()

    def _build_navbar(self) -> None:
        """Render the always-visible top bar.

        The menu button (narrow windows only), the logo and the app title sit
        on the left; the File/Export/About actions, the color-scheme toggle
        and the language toggle on the right.
        """
        with ui.header(wrap=False).classes("fev-navbar"):
            # static/frame.js opens the rail and keeps aria-expanded current.
            self.menu_button = _button(icon="menu", variant="icon").props(
                f'aria-label="{self.t("nav.sections")}" aria-expanded=false'
            )
            self.menu_button.classes("fev-menu")
            with ui.element("div").classes("fev-lockup"):
                ui.html(_inline_logo_svg()).classes("fev-logo")
                with ui.element("div").classes("fev-lockup-text"):
                    ui.label(self.t("about.app_name")).classes("fev-wordmark")
                    ui.label(self.t("nav.product")).classes("fev-product")
            with ui.element("div").classes("fev-actions"):
                for key, icon, handler in (
                    ("nav.file", "folder_open", self.open_file_dialog),
                    ("nav.export", "download", self.export_forecast_csv),
                    ("nav.about", "info", self.about_dialog.open),
                ):
                    # The label is hidden on phones, so name it explicitly.
                    _button(self.t(key), icon=icon, on_click=handler).props(
                        f'aria-label="{self.t(key)}"'
                    )
                self.color_scheme_button = (
                    _button(
                        icon=_color_scheme_icon(self.color_scheme),
                        on_click=self.cycle_color_scheme,
                        variant="icon",
                    )
                    .props(f'aria-label="{self.t("nav.color_scheme")}"')
                    .tooltip(self.t("nav.color_scheme"))
                )
                self.language_toggle = ui.toggle(
                    {
                        code: _LANGUAGE_TOGGLE_LABELS[code]
                        for code in _available_languages()
                    },
                    value=self.language,
                    on_change=lambda e: self.set_language(e.value),
                )
                self.language_toggle.classes("fev-segments").props(
                    "unelevated toggle-color=fev-on toggle-text-color=fev-on "
                    f'role=group aria-label="{self.t("nav.language")}"'
                ).tooltip(self.t("nav.language"))

    def _build_rail(self) -> ui.element:
        """Render the empty section rail.

        Returns:
            The ``nav`` element, filled by :meth:`_fill_rail` once the
            sections it links to exist.
        """
        with ui.element("aside").classes("fev-rail") as rail:
            self.menu_button.props(f"aria-controls={rail.html_id}")
            with ui.element("nav").props(
                f'aria-label="{self.t("nav.sections")}"'
            ) as nav:
                ui.label(self.t("nav.sections")).classes("fev-rail-title")
        return nav

    def _fill_rail(
        self, nav: ui.element, sections: list[tuple[str, str, ui.element]]
    ) -> None:
        """Add one link per page section to the rail.

        The links are plain anchors; ``static/frame.js`` scrolls the target
        into view inside its own frame and marks the active link.

        Args:
            nav: The rail's ``nav`` element.
            sections: ``(title, icon, element)`` per section, in page order.
        """
        with nav:
            for title, icon, section in sections:
                with ui.element("a").props(f'href="#{section.html_id}"'):
                    ui.icon(icon).props("aria-hidden=true")
                    ui.label(title)

    def set_language(self, language: str) -> None:
        """Switch the UI language and reload the page in that language.

        The choice is persisted to the cached state first (so the current,
        possibly unsaved, widget values survive the reload), then the page is
        reloaded so every widget is rebuilt with the new translator. Reloading
        avoids having to track and re-label every widget individually.

        Args:
            language: The requested language code; unknown codes are normalized
                to the default (English).
        """
        normalized = _normalize_language(language)
        if normalized == self.language:
            return
        if self.cache_protected:
            # The reload would drop the choice and every unsaved input.
            ui.notify(self.t("notify.autosave_off"), type="warning")
            self.language_toggle.value = self.language
            return
        self.language = normalized
        self.t = _make_translator(normalized)
        self._save_state("notify.language_persist_fail")
        ui.navigate.reload()

    def cycle_color_scheme(self) -> None:
        """Advance the color scheme to the next option (auto → light → dark)."""
        self.set_color_scheme(_next_color_scheme(self.color_scheme))

    def set_color_scheme(self, scheme: ColorScheme) -> None:
        """Apply a color scheme live and persist the choice.

        Updates the page's dark-mode element (no reload needed) and the navbar
        toggle's icon, then saves the choice to the cached state so it survives a
        reload. Auto defers to the OS/browser ``prefers-color-scheme`` setting.

        Args:
            scheme: The color scheme to switch to.
        """
        self.color_scheme = scheme
        self.dark_mode.value = _scheme_to_dark_mode(scheme)
        self.dark_mode.update()
        self.color_scheme_button.props(f"icon={_color_scheme_icon(scheme)}")
        self.color_scheme_button.update()
        self._save_state("notify.color_scheme_persist_fail")

    def set_log_scale(self, log_scale: bool) -> None:
        """Switch the capital (y) axis between linear and logarithmic scale.

        Re-renders the existing chart in place (no reload): swaps the y-axis
        config and re-runs the forecast so the series are rebuilt with (or
        without) the log-scale floor clipping, then persists the choice to the
        cached state so the toggle survives a reload.

        Args:
            log_scale: ``True`` to use a logarithmic scale, ``False`` for linear.
        """
        self.log_scale = log_scale
        self.chart.options["yAxis"] = _chart_y_axis(log_scale)
        self.run_forecast()
        self._save_state("notify.color_scheme_persist_fail")

    def set_chart_todays_money(self, todays_money: bool) -> None:
        """Show the forecast chart in today's money or that of each year.

        Args:
            todays_money: ``True`` to divide by the price level.
        """
        self.chart_todays_money = todays_money
        self.run_forecast()
        # Saved also when the inputs give no forecast.
        self._save_state()

    def _build_file_dialog(self) -> None:
        """Build the File window holding the save/load/delete profile controls.

        Binds :attr:`profile_name_input` and :attr:`profile_select`, which the
        save/load/delete handlers read from.
        """
        with (
            ui.dialog() as dialog,
            ui.card().classes("w-[460px] max-w-full p-4 gap-2"),
        ):
            self.file_dialog = dialog
            with ui.row().classes("w-full items-center justify-between"):
                _heading(self.t("file.title"))
                _button(
                    icon="close", on_click=dialog.close, variant="icon quiet"
                ).props(f'aria-label="{self.t("about.close")}"')
            ui.label(self.t("file.description")).classes("text-xs fev-muted")
            with ui.row().classes("w-full gap-2 items-end"):
                self.profile_name_input = ui.input(
                    label=self.t("file.profile_name"),
                ).classes("flex-1")
                _button(
                    self.t("file.save"),
                    on_click=self.save_profile,
                    variant="primary",
                )
            with ui.row().classes("w-full gap-2 items-end"):
                self.profile_select = ui.select(
                    options=self.profile_store.list_profiles(),
                    label=self.t("file.saved_profiles"),
                    with_input=True,
                ).classes("flex-1")
                _button(self.t("file.load"), on_click=self.load_profile)
                _button(
                    self.t("file.delete"),
                    on_click=self.delete_profile,
                    variant="danger",
                )

    def _build_about_dialog(self) -> None:
        """Build the About window with the version and the disclaimer."""
        with (
            ui.dialog() as dialog,
            ui.card().classes("w-[460px] max-w-full p-4 gap-2 items-center"),
        ):
            self.about_dialog = dialog
            ui.html(_inline_logo_svg()).classes("w-12 h-12")
            _heading(self.t("about.app_name"))
            ui.label(_version_label_text()).classes("text-sm fev-muted")
            ui.label(self.t("disclaimer.about")).classes("text-sm")
            _button(self.t("about.close"), on_click=dialog.close)

    def build_assets(self) -> list[Asset]:
        """Build asset objects from the current UI rows.

        Returns:
            List of assets for the forecast.
        """
        return [_asset_from_row(row) for row in self.asset_rows]

    def render_asset_rows(self) -> None:
        """Render the asset input rows.

        The rows go into a fresh column that replaces the old one as a whole.
        Clearing the rows one by one let the browser lay out the half-built
        list, and the shorter inputs frame then jumped up (lost its scroll
        position); a whole new subtree is attached in one step.
        """
        self._assets_slot.clear()
        with self._assets_slot:
            self.assets_container = ui.column().classes("w-full gap-2")
        self._age_dependent_notes.clear()
        self._row_tiles.clear()
        for index, row in enumerate(self.asset_rows):
            with self.assets_container:
                refresh = _render_asset_row(
                    index,
                    row,
                    self.update_asset_row,
                    self.remove_asset_row,
                    self.t,
                    self._saver_ages,
                    self._tax_saving,
                    self._currency,
                    self._row_tiles,
                )
            if refresh is not None:
                self._age_dependent_notes.append(refresh)

    # ── "When can I retire?" ──────────────────
    def _build_retirement_answers(self) -> None:
        """Build the two answers above the chart, still without content."""
        _panel_header(self.t("retire.title"), self.t("retire.help"), level=3)
        with ui.element("div").classes("fev-answers").props("role=status"):
            with ui.element("div"):
                ui.label(self.t("retire.age")).classes("text-xs fev-muted")
                self.retirement_age_answer, self.retirement_age_scenario = (
                    self._answer_line()
                )
                self.retirement_age_note = ui.label().classes("fev-note")
            with ui.element("div"):
                self.max_withdrawal_caption = ui.label().classes(
                    "text-xs fev-muted"
                )
                self.max_withdrawal_answer, self.max_withdrawal_scenario = (
                    self._answer_line()
                )
        self.retirement_scenario_note = ui.label().classes("fev-note")

    def _answer_line(self) -> tuple[ui.label, ui.label]:
        """Build one answer: the entered value, then its faded scenario.

        Returns:
            The label of the entered value and that of the scenario.
        """
        with ui.element("div").classes("fev-answer fev-answer-line"):
            answer = ui.label()
            with ui.element("span").classes("fev-answer-scenario") as part:
                ui.label(self.t("retire.scenario_label")).classes(
                    "fev-sr-only"
                )
                scenario = ui.label()
        part.bind_visibility_from(scenario, "text", backward=bool)
        return answer, scenario

    def _drop_retirement_answers(self) -> None:
        """Stop a running search and take outdated answers off the page."""
        if self._retirement_search is not None:
            self._retirement_search.cancel()
            self._retirement_search = None
        self.max_withdrawal_caption.text = self.t("retire.withdrawal")
        for answer in (self.retirement_age_answer, self.max_withdrawal_answer):
            answer.text = self.t("retire.unavailable")
        for label in (
            self.retirement_age_note,
            self.retirement_age_scenario,
            self.max_withdrawal_scenario,
            self.retirement_scenario_note,
        ):
            label.text = ""

    def _show_retirement_answers(
        self, profile: UserProfile, answers: RetirementAnswers
    ) -> None:
        """Show finished answers."""
        texts = _retirement_texts(answers, profile, self.t)
        self.retirement_age_answer.text = texts.age
        self.retirement_age_scenario.text = texts.age_scenario
        self.retirement_age_note.text = texts.age_note
        self.max_withdrawal_answer.text = texts.withdrawal
        self.max_withdrawal_scenario.text = texts.withdrawal_scenario
        self.retirement_scenario_note.text = (
            self.t("retire.scenario_note") if texts.age_scenario else ""
        )

    def _refresh_retirement_answers(self, inputs: ForecastInputs) -> None:
        """Answer both questions for valid inputs, in the background.

        Args:
            inputs: Inputs for which the forecast has just succeeded.
        """
        profile = inputs[0]
        if profile.retirement_age > profile.current_age_years:
            self.max_withdrawal_caption.text = self.t(
                "retire.withdrawal_at"
            ).format(age=profile.retirement_age)
        known = self._retirement_answers
        if known is not None and known[0] == inputs:
            self._show_retirement_answers(profile, known[1])
            return
        for answer in (self.retirement_age_answer, self.max_withdrawal_answer):
            answer.text = self.t("retire.pending")
        for label in (
            self.retirement_age_scenario,
            self.max_withdrawal_scenario,
            self.retirement_scenario_note,
        ):
            label.text = ""
        self._retirement_search = background_tasks.create(
            self._search_retirement_answers(inputs),
            name="retirement search",
        )

    async def _search_retirement_answers(self, inputs: ForecastInputs) -> None:
        """Run the search in small steps, so that the page keeps reacting.

        A new forecast cancels this task (:meth:`_drop_retirement_answers`),
        so it can only ever show answers for the inputs on the page.
        """
        await asyncio.sleep(_RETIREMENT_SEARCH_DELAY_S)
        search = _search_answers(*inputs)
        try:
            while True:
                next(search)
                await asyncio.sleep(0)
                if self.retirement_age_answer.is_deleted:
                    return
        except StopIteration as finished:
            answers: RetirementAnswers = finished.value
        except Exception:
            # Another age or withdrawal can fail where the entered one works,
            # for example with an amount that gets too large.
            self._retirement_search = None
            self._drop_retirement_answers()
            _logger.exception("The retirement search failed")
            return
        self._retirement_answers = (inputs, answers)
        self._show_retirement_answers(inputs[0], answers)

    def _build_forecast_inputs(self) -> ForecastInputs:
        """Assemble the forecast inputs from the current widget values.

        Reads the profile, asset rows, and withdrawal/state-pension inputs and
        builds the engine's typed inputs. Shared by :meth:`run_forecast` and
        :meth:`export_forecast_csv` so both project the exact same scenario.

        Returns:
            A ``(profile, assets, withdrawal)`` tuple ready for
            :func:`forecast_wealth`; the withdrawal always carries a
            :class:`StatePension`.
        """
        snapshot = self._state_snapshot()
        return _forecast_inputs(
            self.asset_rows,
            snapshot["profile"],
            snapshot["withdrawal"],
            start_year=date.today().year,
        )

    def run_forecast(self) -> None:
        """Run the forecast and update the UI outputs."""
        self._drop_retirement_answers()
        try:
            profile, assets, withdrawal = self._build_forecast_inputs()
            # State-pension estimates (display-only). The business math lives
            # in finev.pension; the UI only renders the results.
            config = get_config()
            state_pension = withdrawal.state_pension
            assert state_pension is not None  # always built above
            monthly_growth_per_working_year_computed = (
                state_pension.monthly_growth_per_working_year
            )
            pension_start_age = state_pension.start_age
            penalty_fraction = early_retirement_penalty_fraction(
                pension_start_age, config.drv
            )
            years_remaining = max(
                0, profile.retirement_age - profile.current_age_years
            )
            gross_pension = estimate_pension_at_start(
                current_monthly_amount=state_pension.current_monthly_amount,
                monthly_growth_per_working_year=(
                    monthly_growth_per_working_year_computed
                ),
                years_until_retirement=years_remaining,
                penalty_fraction=penalty_fraction,
                salary_growth_rate=state_pension.salary_growth_rate,
            )

            self.state_pension_growth_display.text = _format_currency(
                monthly_growth_per_working_year_computed,
                profile.currency,
            ) + self.t("common.pm_suffix")
            self.state_pension_growth_display.update()
            if penalty_fraction > 0:
                penalty_monthly = (
                    monthly_growth_per_working_year_computed * penalty_fraction
                )
                self.state_pension_penalty_display.text = self.t(
                    "pension.penalty"
                ).format(
                    amount=_format_currency(penalty_monthly, profile.currency),
                    pct=f"{penalty_fraction * 100:.1f}%",
                )
            else:
                self.state_pension_penalty_display.text = self.t(
                    "pension.no_penalty"
                )
            self.state_pension_penalty_display.update()
            self.state_pension_achieved_display.text = self.t(
                "pension.achieved"
            ).format(
                age=pension_start_age,
                amount=_format_currency(gross_pension, profile.currency),
                years=years_remaining,
                ret=profile.retirement_age,
            )
            self.state_pension_achieved_display.update()

            explained = explain_forecast(profile, assets, withdrawal)
            df = explained.wealth
            scenario = _scenario_total(profile, assets, withdrawal)

            display_df = _yearly_display_frame(df)
            asset_columns = _asset_value_columns(assets)
            # The chart may show today's money; the table never does.
            chart_yearly = display_df
            total = df["total"]
            if self.chart_todays_money:
                levels = explained.cashflow["price_level"]
                chart_yearly = _yearly_in_todays_money(
                    display_df, asset_columns, levels
                )
                total = _in_todays_money(total, levels)
                if scenario is not None:
                    scenario = _in_todays_money(
                        scenario,
                        _scenario_price_levels(
                            profile, explained.cashflow["month_index"]
                        ),
                    )
        except OverflowError:
            ui.notify(self.t("notify.values_too_large"), type="negative")
            return
        except (ValueError, KeyError) as error:
            ui.notify(str(error), type="negative")
            return

        age_labels = [
            f"{int(age)}" for age in display_df["age_years"].tolist()
        ]
        rounded = display_df.copy()
        rounded["age"] = age_labels
        numeric_columns = rounded.select_dtypes(include="number").columns
        rounded[numeric_columns] = (
            rounded[numeric_columns].round(0).astype(int)
        )

        self.table.columns = _forecast_table_columns(
            asset_columns,
            self.t,
            has_social_insurance=SOCIAL_INSURANCE_COLUMN in display_df,
            has_depot_subsidy=DEPOT_SUBSIDY_COLUMN in display_df,
        )
        self.table.rows = rounded.to_dict(orient="records")
        self.table.update()

        self.chart.options["xAxis"]["data"] = age_labels
        # An asset may be named "total" too; its column is taken once.
        chart_columns = list(dict.fromkeys(asset_columns))
        series = _chart_series(
            chart_yearly[chart_columns].round(0).astype(int),
            asset_columns,
            self.log_scale,
        )
        if scenario is not None:
            series = _add_scenario_band(
                series,
                _yearly_scenario_band(total, scenario, display_df),
                self.t,
                self.log_scale,
            )
        self.chart.options["series"] = series
        self.chart.options["tooltip"] = _chart_tooltip(
            has_scenario=scenario is not None
        )
        self.chart.update()

        final_total = float(total.iloc[-1])
        self.summary_label.text = self.t(
            "forecast.total_todays_money"
            if self.chart_todays_money
            else "forecast.total"
        ).format(
            age=profile.end_age,
            amount=_format_currency(final_total, profile.currency),
        )
        if scenario is not None:
            self.summary_label.text += self.t(
                "forecast.total_scenario"
            ).format(
                scenario=_format_currency(
                    float(scenario.iloc[-1]), profile.currency
                )
            )
        self.cashflow_panel.show(explained, profile.currency)
        self._warn_about_uninvested_income(df)
        self._refresh_retirement_answers((profile, assets, withdrawal))
        self._save_state()

    def _warn_about_uninvested_income(self, df: pd.DataFrame) -> None:
        """Ask for an ETF or Cash asset when income has nowhere to go.

        Only when the problem starts, not on every forecast while it lasts.

        Args:
            df: Monthly forecast frame of the entered values.
        """
        had_problem = self._had_uninvested_income
        self._had_uninvested_income = UNINVESTED_INCOME_COLUMN in df
        if had_problem or not self._had_uninvested_income:
            return
        first = df[df[UNINVESTED_INCOME_COLUMN] > 0].iloc[0]
        ui.notify(
            self.t("notify.uninvested_income").format(
                age=int(first["age_years"])
            ),
            type="warning",
            # The default white is hard to read on yellow.
            textColor="black",
            multi_line=True,
            timeout=_WARNING_TIMEOUT_MS,
            close_button=self.t("about.close"),
        )

    def _save_todays_money(self) -> None:
        """Persist the switch of the living-costs chart."""
        self.todays_money = self.cashflow_panel.todays_money
        self._save_state()

    def export_forecast_csv(self) -> None:
        """Export the detailed monthly forecast as a CSV download.

        Recomputes the full monthly forecast for the current inputs — every
        month and every column the engine produces, not the rounded yearly view
        shown in the table — and streams it to the browser as a CSV download,
        which the browser routes to the user's download folder.
        """
        try:
            profile, assets, withdrawal = self._build_forecast_inputs()
            df = forecast_wealth(
                profile=profile,
                assets=assets,
                withdrawal=withdrawal,
            )
        except OverflowError:
            ui.notify(self.t("notify.values_too_large"), type="negative")
            return
        except (ValueError, KeyError) as error:
            ui.notify(str(error), type="negative")
            return
        ui.download.content(
            _forecast_csv(df), _export_csv_filename(), "text/csv"
        )

    def _state_snapshot(self) -> dict[str, Any]:
        """Build a serializable snapshot of the current UI inputs.

        Shared by the autosave cache and the named-profile store so both persist
        an identical shape. The state-pension growth is recomputed from the
        annual income (it is a display-only derived figure).

        Returns:
            A dict with ``assets``, ``profile`` and ``withdrawal`` keys.
        """
        return {
            "language": self.language,
            "color_scheme": self.color_scheme.value,
            "log_scale": self.log_scale,
            "chart_todays_money": self.chart_todays_money,
            "todays_money": self.todays_money,
            "assets": [_normalize_asset_row(row) for row in self.asset_rows],
            "profile": {
                **self._profile_values(),
                "scenario": dict(self.profile_scenario),
            },
            "withdrawal": {
                **self._withdrawal_values(),
                "scenario": dict(self.pension_scenario),
            },
        }

    def _currency(self) -> str:
        """Return the entered currency."""
        return str(self.currency.value or "EUR")

    def _profile_values(self) -> dict[str, Any]:
        """Return the entered profile values, as the state saves them."""
        return {
            "current_age_years": int(self.current_age_years.value or 0),
            "current_age_months": int(self.current_age_months.value or 0),
            "retirement_age": int(self.retirement_age.value or 0),
            "end_age": int(self.end_age.value or 0),
            "currency": self._currency(),
            "average_inflation_rate_pct": float(
                self.average_inflation_rate.value or 0.0
            ),
            "debt_interest_rate_pct": float(
                self.debt_interest_rate.value or 0.0
            ),
            "filing_status": str(self.filing_status.value),
            "partner_income": float(self.partner_income.value or 0),
            "has_children": bool(self.has_children.value),
            "annual_income": float(self.annual_income.value or 0),
            "annual_salary_growth_pct": float(
                self.annual_salary_growth.value or 0.0
            ),
        }

    def _withdrawal_values(self) -> dict[str, Any]:
        """Return the entered withdrawal values, as the state saves them.

        The state-pension growth is recomputed from the annual income (it is
        a display-only derived figure).
        """
        monthly_growth = estimate_monthly_growth_per_working_year(
            float(self.annual_income.value or 0), get_config().drv
        )
        return {
            "monthly_withdrawal": float(self.withdrawal_input.value or 0),
            "state_pension_current_monthly_amount": float(
                self.state_pension_current_monthly_amount.value or 0
            ),
            "state_pension_growth_per_working_year": float(monthly_growth),
            "state_pension_start_age": int(
                self.state_pension_start_age.value or 67
            ),
            "state_pension_adjustment_rate_pct": float(
                self.state_pension_adjustment_rate.value or 0.0
            ),
        }

    def _number(
        self,
        label_key: str,
        value: Any,
        decimals: int = 0,
        **options: Any,
    ) -> ui.number:
        """Render a number input of the profile or the state pension tile.

        Args:
            label_key: Catalog key of the label.
            value: The entered value.
            decimals: Decimals shown and stored.
            **options: Further arguments of ``ui.number``.

        Returns:
            The input; a commit reruns the forecast.
        """
        return _commit_on_enter(
            ui.number(
                label=self.t(label_key),
                value=value,
                format=f"%.{decimals}f",
                precision=decimals,
                **options,
            ).classes("w-full"),
            self._commit_profile_edit,
        )

    def _build_profile_tile(
        self, profile: dict[str, Any], withdrawal: dict[str, Any]
    ) -> None:
        """Build the inputs of the profile tile with their sliders."""
        t = self.t
        self.profile_tile = tile = _ScenarioTile(
            lambda: t("profile.section"),
            self._profile_tile_values,
            lambda: self.profile_scenario,
            self._save_profile_scenario,
            self._currency,
            t,
        )
        with ui.row().classes("w-full items-center no-wrap"):
            with ui.element("div").classes("flex-1"):
                _panel_header(t("profile.section"), t("panel.profile.help"))
            tile.reset_button()
        number = self._number

        def slider(field: str, widget: ui.number, key: str) -> ui.number:
            tile.slider(field, widget, t(key))
            return widget

        with _params():
            with ui.element("div").classes("fev-param-wide fev-param-pair"):
                self.current_age_years = number(
                    "profile.current_age_years", profile["current_age_years"]
                )
                self.current_age_months = number(
                    "profile.current_age_months",
                    profile["current_age_months"],
                    min=0,
                    max=11,
                )
            self.retirement_age = slider(
                "retirement_age",
                number("profile.retirement_age", profile["retirement_age"]),
                "profile.retirement_age",
            )
            with ui.element("div").classes("fev-param-wide fev-param-pair"):
                self.end_age = number("profile.end_age", profile["end_age"])
                self.currency = _commit_on_enter(
                    ui.input(
                        label=t("profile.currency"),
                        value=profile["currency"],
                    ).classes("w-full"),
                    self._commit_profile_edit,
                )
            self.withdrawal_input = slider(
                "monthly_withdrawal",
                number(
                    "profile.monthly_withdrawal",
                    withdrawal["monthly_withdrawal"],
                    min=0,
                    step=50,
                ),
                "profile.monthly_withdrawal",
            )
            self.average_inflation_rate = slider(
                "average_inflation_rate_pct",
                number(
                    "profile.inflation",
                    profile["average_inflation_rate_pct"],
                    2,
                    min=_MIN_ANNUAL_RATE_PCT,
                    step=0.1,
                ),
                "profile.inflation",
            )
            self.debt_interest_rate = slider(
                "debt_interest_rate_pct",
                number(
                    "profile.debt_interest",
                    profile["debt_interest_rate_pct"],
                    2,
                    min=0,
                    step=0.1,
                ),
                "profile.debt_interest",
            )
            self.filing_status = ui.select(
                {
                    status.value: t(f"profile.filing_status_{status.value}")
                    for status in FilingStatus
                },
                label=t("profile.filing_status"),
                value=profile["filing_status"],
                on_change=lambda _: self._change_filing_status(),
            ).classes("w-full fev-param-wide")
            self._partner_inputs = ui.element("div").classes("fev-param-wide")
            with self._partner_inputs, _params():
                self.partner_income = slider(
                    "partner_income",
                    number(
                        "profile.partner_income",
                        profile["partner_income"],
                        min=0,
                        step=1000,
                    ),
                    "profile.partner_income",
                )
            self._show_partner_inputs()
            self.has_children = ui.checkbox(
                t("profile.has_children"),
                value=profile["has_children"],
                on_change=lambda e: self._commit_profile_edit(e.value),
            ).classes("fev-param-wide")
        assert tuple(tile.sliders) == _PROFILE_FIELDS

    def _show_partner_inputs(self) -> None:
        """Show the income of the partner only for a couple."""
        self._partner_inputs.set_visibility(
            self.filing_status.value == FilingStatus.MARRIED.value
        )

    def _change_filing_status(self) -> None:
        """Switch between a single person and a couple."""
        self._show_partner_inputs()
        self._commit_profile_edit(None)

    def _build_pension_tile(
        self, profile: dict[str, Any], withdrawal: dict[str, Any]
    ) -> None:
        """Build the inputs of the state pension tile with their sliders."""
        t = self.t
        self.pension_tile = tile = _ScenarioTile(
            lambda: t("pension.section"),
            self._pension_tile_values,
            lambda: self.pension_scenario,
            self._save_pension_scenario,
            self._currency,
            t,
        )
        with ui.row().classes("w-full items-center no-wrap"):
            with ui.element("div").classes("flex-1"):
                _panel_header(t("pension.section"), t("panel.pension.help"))
            tile.reset_button()
        number = self._number

        def slider(field: str, widget: ui.number, key: str) -> ui.number:
            tile.slider(field, widget, t(key))
            return widget

        with _params():
            self.state_pension_current_monthly_amount = slider(
                "state_pension_current_monthly_amount",
                number(
                    "pension.now_monthly",
                    withdrawal["state_pension_current_monthly_amount"],
                    min=0,
                    step=50,
                ),
                "pension.now_monthly",
            )
            self.annual_income = slider(
                "annual_income",
                number(
                    "pension.annual_income",
                    profile.get("annual_income", 50000.0),
                    min=0,
                    step=1000,
                ),
                "pension.annual_income",
            )
            self.state_pension_growth_display = ui.label(
                _format_currency(
                    withdrawal["state_pension_growth_per_working_year"],
                    profile["currency"],
                )
                + t("common.pm_suffix")
            ).classes("fev-param-wide")
            self.annual_salary_growth = slider(
                "annual_salary_growth_pct",
                number(
                    "pension.salary_growth",
                    profile.get("annual_salary_growth_pct", 0.5),
                    1,
                    min=_MIN_ANNUAL_RATE_PCT,
                    step=0.1,
                ),
                "pension.salary_growth",
            )
            self.state_pension_start_age = slider(
                "state_pension_start_age",
                number(
                    "pension.start_age",
                    withdrawal["state_pension_start_age"],
                    min=STATE_PENSION_MIN_START_AGE,
                    max=STATE_PENSION_MAX_START_AGE,
                    step=1,
                ),
                "pension.start_age",
            )
            # Read-only: estimated early-retirement penalty.
            self.state_pension_penalty_display = ui.label("").classes(
                "fev-param-wide"
            )
            self.state_pension_adjustment_rate = slider(
                "state_pension_adjustment_rate_pct",
                number(
                    "pension.adjustment_rate",
                    withdrawal["state_pension_adjustment_rate_pct"],
                    2,
                    min=_MIN_ANNUAL_RATE_PCT,
                    step=0.1,
                ),
                "pension.adjustment_rate",
            )
            # Read-only: total achieved monthly pension.
            self.state_pension_achieved_display = ui.label("").classes(
                "fev-param-wide"
            )
        assert tuple(sorted(tile.sliders)) == tuple(sorted(_PENSION_FIELDS))

    def build(self) -> None:
        """Construct the page widgets and render the initial forecast."""
        profile_state = self.profile_state
        withdrawal_state = self.withdrawal_state
        # The stylesheet follows the active scheme through Quasar's
        # ``body--dark`` class; the script drives the section rail and recolors
        # the chart. ``None`` lets NiceGUI follow the OS/browser
        # ``prefers-color-scheme`` preference (auto).
        ui.add_head_html(f"<style>{_theme_css()}</style>")
        ui.add_head_html(f"<script>{_frame_js()}</script>")
        # Cap panel help tooltips to a readable column. Quasar's position engine
        # overwrites an inline max-width, so this rule needs ``!important``.
        ui.add_head_html(f"<style>{_help_tip_css()}</style>")
        self.dark_mode = ui.dark_mode(
            value=_scheme_to_dark_mode(self.color_scheme)
        )
        self._build_file_dialog()
        self._build_about_dialog()
        self._build_navbar()
        # Drop the default page padding so the shell owns the full height under
        # the top bar; the inputs and the outputs then scroll within their own
        # frames instead of the whole page scrolling as one.
        ui.query(".nicegui-content").classes("p-0 gap-0")
        with ui.element("div").classes("fev-shell"):
            rail_nav = self._build_rail()
            # Constrain the content to the configured max width (centred by
            # the stylesheet); an empty style means full width.
            with (
                ui.element("main")
                .classes("fev-content")
                .style(self.ui_config.content_max_width_style),
                ui.element("div").classes("fev-lab"),
            ):
                # ── Inputs (independent scroll frame) ─
                with ui.element("div").classes("fev-frame fev-inputs"):
                    with ui.card().classes(
                        "w-full p-3 fev-section"
                    ) as profile_card:
                        self._build_profile_tile(
                            profile_state, withdrawal_state
                        )
                    with ui.card().classes(
                        "w-full p-3 fev-section"
                    ) as pension_card:
                        self._build_pension_tile(
                            profile_state, withdrawal_state
                        )
                    # The values of both tiles exist only now.
                    self.profile_tile.refresh()
                    self.pension_tile.refresh()

                    with ui.card().classes(
                        "w-full p-3 fev-section fev-assets"
                    ) as assets_card:
                        _panel_header(
                            self.t("assets.section"),
                            self.t("panel.assets.help"),
                        )
                        ui.label(self.t("assets.defaults_note")).classes(
                            "text-xs fev-muted"
                        )

                        self._assets_slot = ui.element("div").classes("w-full")
                        self.render_asset_rows()

                        with ui.row().classes("gap-2"):
                            _button(
                                self.t("assets.add"),
                                on_click=self.add_asset_row,
                                icon="add",
                            )
                            _button(
                                self.t("assets.reset"),
                                on_click=self.reset_state,
                                variant="danger",
                            )

                # ── Outputs (independent scroll frame) ─
                with ui.element("div").classes("fev-frame"):
                    with ui.element("section").classes(
                        "fev-output fev-section"
                    ) as chart_section:
                        _panel_header(
                            self.t("forecast.chart"),
                            self.t("panel.chart.help"),
                        )
                        with ui.row().classes(
                            "w-full items-center justify-between"
                        ):
                            self.summary_label = ui.label(
                                self.t("forecast.none")
                            ).classes("text-sm")
                            with ui.row().classes("items-center gap-4"):
                                self.log_scale_toggle = ui.switch(
                                    self.t("chart.log_scale"),
                                    value=self.log_scale,
                                    on_change=lambda e: self.set_log_scale(
                                        e.value
                                    ),
                                ).props("dense")
                                self.chart_todays_money_toggle = ui.switch(
                                    self.t("cashflow.todays_money"),
                                    value=self.chart_todays_money,
                                    on_change=lambda e: (
                                        self.set_chart_todays_money(e.value)
                                    ),
                                ).props("dense")
                        self._build_retirement_answers()
                        # Tight margins keep the age axis in view on laptops.
                        ui.label(self.t("disclaimer.notice")).classes(
                            "text-xs fev-muted -mt-2 -mb-1"
                        )
                        # shrink-0 keeps the chart at its fixed height: the
                        # ECharts canvas is absolutely positioned, so as a flex
                        # child its content height is 0 and flex-shrink would
                        # collapse the chart and hide the plot.
                        self.chart = ui.echart(
                            _build_chart_options(self.log_scale)
                        ).classes("fev-chart w-full h-[500px] shrink-0")
                    with ui.element("section").classes(
                        "fev-output fev-section"
                    ) as cashflow_section:
                        self.cashflow_panel = _CashflowPanel(
                            self.t, self.todays_money, self._save_todays_money
                        )
                        self.cashflow_panel.build()
                    with ui.element("section").classes("fev-output"):
                        self.cashflow_panel.build_details()
                    with ui.element("section").classes(
                        "fev-output fev-section"
                    ) as table_section:
                        _heading(self.t("forecast.table"))
                        self.table = (
                            ui.table(
                                columns=[], rows=[], row_key="month_index"
                            )
                            .props("dense flat separator=horizontal")
                            .classes("w-full text-xs")
                        )
        self._fill_rail(
            rail_nav,
            [
                (self.t("profile.section"), "person", profile_card),
                (self.t("pension.section"), "account_balance", pension_card),
                (self.t("assets.section"), "savings", assets_card),
                (self.t("forecast.chart"), "show_chart", chart_section),
                (self.t("cashflow.title"), "payments", cashflow_section),
                (self.t("forecast.table"), "table_rows", table_section),
            ],
        )

        self.run_forecast()
        self._show_load_notices()


def build_wealth_page() -> None:
    """Construct the wealth forecast page and bind its update logic."""
    _WealthPage().build()
