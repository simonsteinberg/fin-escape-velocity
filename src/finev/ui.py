"""NiceGUI page composition for the wealth forecast app."""

from __future__ import annotations

import asyncio
import html
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from nicegui import background_tasks, ui

from finev.config import get_config
from finev.forecast import DEPOT_SUBSIDY_COLUMN, forecast_wealth
from finev.forecast import scenario_rate as _scenario_rate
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
    InheritanceRelationship,
    InvestmentKind,
    StatePension,
    UserProfile,
    WithdrawalPlan,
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
from finev.ui_state import (
    GAIN_SLIDER_FIELD as _GAIN_SLIDER_FIELD,
)
from finev.ui_state import (
    MAX_DEPOT_TAX_RATE_PCT as _MAX_DEPOT_TAX_RATE_PCT,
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
    load_asset_rows as _load_asset_rows,
)
from finev.ui_state import (
    load_cached_state as _load_cached_state,
)
from finev.ui_state import (
    load_color_scheme as _load_color_scheme,
)
from finev.ui_state import (
    load_language as _load_language,
)
from finev.ui_state import (
    load_log_scale as _load_log_scale,
)
from finev.ui_state import (
    load_profile_state as _load_profile_state,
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
from finev.ui_view import (
    depot_subsidy_note as _depot_subsidy_note,
)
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
from finev.ui_view import (
    yearly_scenario_band as _yearly_scenario_band,
)
from finev.uncertainty import ForecastInputs
from finev.uncertainty import scenario_total as _scenario_total

_logger = logging.getLogger(__name__)

#: Pause before the retirement search starts. The browser gets the new chart
#: first, and several quick edits start only one search.
_RETIREMENT_SEARCH_DELAY_S = 0.3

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


#: Step of every scenario slider.
_SLIDER_STEP = 0.05

#: The reset button under a scenario slider, at 0. Quasar moves the slider to
#: any press inside it, so the events must not reach it.
_RESET_LABEL_SLOT = """
<button type="button" class="fev-slider-reset" :class="props.marker.classes"
  :style="props.marker.style" aria-label="{name}" title="{name}"
  @mousedown.stop @touchstart.stop @keydown.stop
  @click.stop="$parent.$emit('reset')">{label}</button>
"""


def _scenario_slider(
    value: float,
    rate_pct: Callable[[], Any],
    commit: Callable[[Any], None],
    rate_label: str,
    decimals: int,
    t: Callable[[str], str],
) -> tuple[ui.slider, Callable[[], None]]:
    """Render the scenario slider of a rate, with the scenario rate above.

    The slider fills the grid cell next to its rate. On phones the rate and
    the slider take a full row each (see ``static/theme.css``). The scenario
    rate, also shown in the thumb bubble, follows the slider while it is
    dragged; the forecast reruns only when the slider is released or reset
    with the button below it.

    Args:
        value: Current slider value, from -1 to +1.
        rate_pct: Returns the entered rate in percent, or ``None``.
        commit: Called with the slider value when the slider is released
            or reset.
        rate_label: Label of the rate, for the accessible name.
        decimals: Decimals of the shown scenario rate.
        t: Translator mapping a catalog key to its localized label.

    Returns:
        The slider and a callable that refreshes the scenario rate, for when
        the entered rate changes.
    """
    with ui.column().classes("w-full gap-0 fev-scenario"):
        label = ui.label().classes("text-xs fev-scenario-rate")
        slider = (
            ui.slider(min=-1, max=1, step=_SLIDER_STEP, value=value)
            .classes("w-full")
            .props(
                'aria-label="'
                + t("rate.slider").format(rate=rate_label)
                + '"'
                # The value is a change in either direction, so no fill
                # from -1: only a button at 0, which resets it.
                + " selection-color=transparent"
                + """ :marker-labels="{0: '0'}\""""
            )
        )
        slider.add_slot(
            "marker-label",
            _RESET_LABEL_SLOT.format(
                name=html.escape(t("rate.reset").format(rate=rate_label)),
                label=html.escape(t("rate.reset_label")),
            ),
        )

    def refresh() -> None:
        try:
            rate = float(rate_pct())
        except TypeError, ValueError:
            shown = ""
            label.text = ""
        else:
            scenario = _scenario_rate(rate, float(slider.value or 0))
            shown = f"{scenario:.{decimals}f}%"
            label.text = t("rate.scenario").format(rate=shown)
        # On its own the thumb bubble shows the raw slider value.
        slider.props["label"] = bool(shown)
        slider.props["label-value"] = shown

    slider.on_value_change(lambda _: refresh())

    def release(event: Any) -> None:
        # The value updates are throttled, the release event is not: after a
        # fast drag or key presses ``slider.value`` can still be an old one.
        slider.value = event.args
        commit(event.args)

    def reset() -> None:
        slider.value = 0
        commit(0)

    slider.on("change", release)
    slider.on("reset", reset)
    refresh()
    return slider, refresh


def _gain_slider(
    index: int,
    row: dict[str, Any],
    rate_input: ui.number,
    on_field_change: Callable[[int, str, Any], None],
    t: Callable[[str], str],
) -> None:
    """Render the scenario slider of an asset row's annual gain."""
    _, refresh = _scenario_slider(
        float(row.get(_GAIN_SLIDER_FIELD) or 0),
        lambda: rate_input.value,
        lambda value: on_field_change(index, _GAIN_SLIDER_FIELD, value),
        t("asset.annual_gain"),
        1,
        t,
    )
    rate_input.on_value_change(lambda _: refresh())


def _render_depot_fields(
    index: int,
    row: dict[str, Any],
    on_field_change: Callable[[int, str, Any], None],
    t: Callable[[str], str],
    saver_ages: Callable[[], tuple[int, int]],
) -> Callable[[], None]:
    """Render the inputs of an Altersvorsorgedepot row.

    Args:
        index: Position of the row (passed back to the callback).
        row: The asset row data to render.
        on_field_change: Called as ``(index, field, value)`` when an input
            changes.
        t: Translator mapping a catalog key to its localized label.
        saver_ages: Returns the current age and the retirement age in months.

    Returns:
        A callable that recomputes the notes from the row and the ages.
    """
    texts = _depot_text_values()
    rules = get_config().avd

    def text(key: str) -> str:
        return t(key).format(**texts)

    def refresh_notes() -> None:
        asset, ages = _asset_from_row(row), saver_ages()
        note.text = _depot_subsidy_note(asset, *ages, t)
        contribution_hint.text = _depot_contribution_hint(asset, *ages, t)

    def commit_switch(value: bool) -> None:
        on_field_change(index, "avd_contribute_after_retirement", value)
        refresh_notes()

    def number(
        field: str, label: str, decimals: int = 0, **limits: Any
    ) -> ui.number:
        def commit(value: Any) -> None:
            on_field_change(index, field, value)
            refresh_notes()

        value = row.get(field)
        return _commit_on_enter(
            ui.number(
                label=text(label),
                value=None if value == "" else value,
                format=f"%.{decimals}f",
                precision=decimals,
                **limits,
            )
            .classes("w-full")
            .props("stack-label"),
            commit,
        )

    lump_sum = row.get("avd_payout_option") == DepotPayoutOption.LUMP_SUM.value
    with ui.grid(columns=2).classes("w-full gap-2"):
        number("current_value", "asset.current_value", min=0, step=1000)
        number(
            "monthly_contribution",
            "asset.monthly_contribution",
            min=0,
            step=10,
        )
        gain = number("annual_gain_rate_pct", "asset.annual_gain", 1, step=0.1)
        _gain_slider(index, row, gain, on_field_change, t)
        number(
            "monthly_contribution_growth_pct",
            "asset.contribution_growth",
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
    with ui.grid(columns=2).classes("w-full gap-2"):
        number("avd_children", "asset.avd_children", min=0, step=1)
        number(
            "avd_child_benefit_end_age",
            "asset.avd_child_benefit_end_age",
            min=0,
            step=1,
        )
        number(
            "avd_marginal_tax_rate_pct",
            "asset.avd_marginal_tax_rate",
            1,
            min=0,
            max=_MAX_DEPOT_TAX_RATE_PCT,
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
    with ui.grid(columns=2).classes("w-full gap-2"):
        number(
            "avd_payout_start_age",
            "asset.avd_payout_start_age",
            min=rules.auszahlungsbeginn_min_alter,
            max=rules.auszahlungsbeginn_max_alter,
            step=1,
        )
        number(
            "avd_payout_end_age",
            "asset.avd_payout_end_age",
            min=rules.auszahlungsplan_ende_min_alter,
            step=1,
        )
        if lump_sum:
            number(
                "avd_lump_sum_ratio_pct",
                "asset.avd_lump_sum_ratio",
                min=0,
                max=rules.teilkapitalauszahlung_max_anteil * 100,
                step=5,
            )
            number(
                "avd_lump_sum_tax_rate_pct",
                "asset.avd_lump_sum_tax_rate",
                1,
                placeholder=texts["lump_tax"],
                min=0,
                max=_MAX_DEPOT_TAX_RATE_PCT,
                step=1,
            )
        number(
            "avd_payout_tax_rate_pct",
            "asset.avd_payout_tax_rate",
            1,
            placeholder=texts["payout_tax"],
            min=0,
            max=_MAX_DEPOT_TAX_RATE_PCT,
            step=1,
        )
    return refresh_notes


def _render_part_time_income_fields(
    index: int,
    row: dict[str, Any],
    on_field_change: Callable[[int, str, Any], None],
    t: Callable[[str], str],
) -> None:
    """Render the inputs of a part-time income row.

    Args:
        index: Position of the row (passed back to the callback).
        row: The asset row data to render.
        on_field_change: Called as ``(index, field, value)`` when an input
            changes.
        t: Translator mapping a catalog key to its localized label.
    """

    def number(field: str, step: int) -> None:
        def commit(value: Any) -> None:
            on_field_change(index, field, value)
            # An emptied field falls back to its default, so show that.
            widget.value = row[field]

        widget = _commit_on_enter(
            ui.number(
                label=t(f"asset.{field}"),
                value=row[field],
                format="%.0f",
                precision=0,
                min=0,
                step=step,
            ).classes("w-full"),
            commit,
        )

    with ui.grid(columns=2).classes("w-full gap-2"):
        number("job_start_age", 1)
        number("job_end_age", 1)
    number("job_monthly_income", 50)


def _render_asset_row(
    index: int,
    row: dict[str, Any],
    on_field_change: Callable[[int, str, Any], None],
    on_remove: Callable[[int], None],
    t: Callable[[str], str],
    saver_ages: Callable[[], tuple[int, int]],
) -> Callable[[], None] | None:
    """Render the widgets for one asset row into the current container.

    Args:
        index: Position of the row (passed back to the callbacks).
        row: The asset row data to render.
        on_field_change: Called as ``(index, field, value)`` when an input
            changes.
        on_remove: Called as ``(index,)`` when the delete button is pressed.
        t: Translator mapping a catalog key to its localized label.
        saver_ages: Returns the current age and the retirement age in months.

    Returns:
        A callable that refreshes the row texts depending on those ages, or
        ``None`` when the row has none.
    """
    with ui.column().classes("w-full gap-1 fev-asset"):
        with ui.row().classes("w-full gap-2 items-center"):
            asset_type = AssetType(str(row.get("type")))
            current_value = float(row.get("current_value") or 0)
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
            with ui.grid(columns=2).classes("w-full gap-2"):
                _commit_on_enter(
                    ui.number(
                        label=t("asset.gross_amount"),
                        value=row.get("inheritance_gross_amount") or 0,
                        format="%.0f",
                        precision=0,
                        min=0,
                        step=10000,
                    ).classes("w-full"),
                    lambda value: on_field_change(
                        index, "inheritance_gross_amount", value
                    ),
                )
                _commit_on_enter(
                    ui.number(
                        label=t("asset.age_at_receipt"),
                        value=row.get("inheritance_age") or 67,
                        format="%.0f",
                        precision=0,
                        min=0,
                        step=1,
                    ).classes("w-full"),
                    lambda value: on_field_change(
                        index, "inheritance_age", value
                    ),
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
            with ui.column().classes("w-full gap-2"):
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
                with ui.grid(columns=2).classes("w-full gap-2"):
                    _commit_on_enter(
                        ui.number(
                            label=t("asset.investment_amount"),
                            value=row.get("investment_amount") or 0,
                            format="%.0f",
                            precision=0,
                            min=0,
                            step=1000,
                        ).classes("w-full"),
                        lambda value: on_field_change(
                            index, "investment_amount", value
                        ),
                    )
                    _commit_on_enter(
                        ui.number(
                            label=t("asset.investment_age"),
                            value=row.get("investment_age") or 67,
                            format="%.0f",
                            precision=0,
                            min=0,
                            step=1,
                        ).classes("w-full"),
                        lambda value: on_field_change(
                            index, "investment_age", value
                        ),
                    )
                    if investment_kind == InvestmentKind.LONG_TERM.value:
                        _commit_on_enter(
                            ui.number(
                                label=t("asset.investment_interest"),
                                value=row.get("investment_interest_rate_pct")
                                or 0,
                                format="%.1f",
                                precision=1,
                                min=0,
                                step=0.1,
                            ).classes("w-full"),
                            lambda value: on_field_change(
                                index, "investment_interest_rate_pct", value
                            ),
                        )
                        _commit_on_enter(
                            ui.number(
                                label=t("asset.investment_monthly_payment"),
                                value=row.get("investment_monthly_payment")
                                or 0,
                                format="%.0f",
                                precision=0,
                                min=0,
                                step=50,
                            ).classes("w-full"),
                            lambda value: on_field_change(
                                index, "investment_monthly_payment", value
                            ),
                        )
        elif asset_type == AssetType.ALTERSVORSORGEDEPOT:
            return _render_depot_fields(
                index, row, on_field_change, t, saver_ages
            )
        elif asset_type == AssetType.PART_TIME_INCOME:
            _render_part_time_income_fields(index, row, on_field_change, t)
        elif asset_type == AssetType.VBL_KLASSIK:
            input_mode = str(row.get("vbl_input_mode", "points"))
            with ui.column().classes("w-full gap-2"):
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
                if input_mode == "euro":
                    _commit_on_enter(
                        ui.number(
                            label=t("asset.vbl_monthly_pension"),
                            value=row.get("vbl_monthly_pension") or 0,
                            format="%.0f",
                            precision=0,
                            min=0,
                            step=50,
                        ).classes("w-full"),
                        lambda value: on_field_change(
                            index, "vbl_monthly_pension", value
                        ),
                    )
                else:
                    _commit_on_enter(
                        ui.number(
                            label=t("asset.vbl_points_label"),
                            value=row.get("vbl_points") or 0,
                            format="%.1f",
                            precision=1,
                            min=0,
                            step=1,
                        ).classes("w-full"),
                        lambda value: on_field_change(
                            index, "vbl_points", value
                        ),
                    )
                with ui.row().classes("w-full gap-2 items-center"):
                    ui.checkbox(
                        t("asset.vbl_still_working"),
                        value=bool(row.get("vbl_still_working", False)),
                        on_change=lambda e, i=index: on_field_change(
                            i,
                            "vbl_still_working",
                            e.value,
                        ),
                    )
                with ui.row().classes("w-full gap-2"):
                    _commit_on_enter(
                        ui.number(
                            label=t("asset.vbl_start_age"),
                            value=row.get("vbl_start_age") or 67,
                            format="%.0f",
                            precision=0,
                            min=0,
                            step=1,
                        ).classes("w-40"),
                        lambda value: on_field_change(
                            index, "vbl_start_age", value
                        ),
                    )
                    _commit_on_enter(
                        ui.number(
                            label=t("asset.vbl_tax_rate"),
                            value=row.get("vbl_tax_rate_pct") or None,
                            format="%.1f",
                            precision=1,
                            min=0,
                            max=100,
                            step=1,
                        ).classes("w-40"),
                        lambda value: on_field_change(
                            index, "vbl_tax_rate_pct", value
                        ),
                    )
        else:

            def commit_current_value(value: Any) -> None:
                on_field_change(index, "current_value", value)
                # Update in place: rebuilding the rows here would lose a click
                # on a row button that ended this edit.
                gains.max = float(row["current_value"] or 0)
                gains.value = row["unrealized_gains"]

            with ui.grid(columns=2).classes("w-full gap-2"):
                _commit_on_enter(
                    ui.number(
                        label=t("asset.current_value"),
                        value=row["current_value"],
                        format="%.0f",
                        precision=0,
                        min=0,
                        step=10000,
                    ).classes("w-full"),
                    commit_current_value,
                )
                gains = _commit_on_enter(
                    ui.number(
                        label=t("asset.unrealized_gains"),
                        value=row.get("unrealized_gains") or 0,
                        format="%.0f",
                        precision=0,
                        min=0,
                        max=current_value,
                        step=10000,
                    ).classes("w-full"),
                    lambda value: on_field_change(
                        index, "unrealized_gains", value
                    ),
                )
                gain = _commit_on_enter(
                    ui.number(
                        label=t("asset.annual_gain"),
                        value=row["annual_gain_rate_pct"],
                        format="%.1f",
                        precision=1,
                        step=0.1,
                    ).classes("w-full"),
                    lambda value: on_field_change(
                        index, "annual_gain_rate_pct", value
                    ),
                )
                _gain_slider(index, row, gain, on_field_change, t)
                _commit_on_enter(
                    ui.number(
                        label=t("asset.monthly_contribution"),
                        value=row["monthly_contribution"],
                        format="%.0f",
                        precision=0,
                        min=0,
                        step=50,
                    ).classes("w-full"),
                    lambda value: on_field_change(
                        index, "monthly_contribution", value
                    ),
                )
                _commit_on_enter(
                    ui.number(
                        label=t("asset.contribution_growth"),
                        value=row.get("monthly_contribution_growth_pct")
                        or 0.0,
                        format="%.1f",
                        precision=1,
                        min=_MIN_ANNUAL_RATE_PCT,
                        step=0.1,
                    ).classes("w-full"),
                    lambda value: on_field_change(
                        index, "monthly_contribution_growth_pct", value
                    ),
                )
            if asset_type == AssetType.CASH:
                with ui.row().classes("w-full gap-2 items-center"):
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
                    with ui.row().classes("w-full gap-2 items-center"):
                        ui.checkbox(
                            t("asset.notgroschen_keep_inflation"),
                            value=bool(
                                row.get("notgroschen_keep_inflation", False)
                            ),
                            on_change=lambda e, i=index: on_field_change(
                                i,
                                "notgroschen_keep_inflation",
                                e.value,
                            ),
                        )
                if row.get("notgroschen", False) and row.get(
                    "notgroschen_keep_inflation", False
                ):
                    _commit_on_enter(
                        ui.number(
                            label=t("asset.notgroschen_inflation"),
                            value=row.get("notgroschen_inflation_rate_pct")
                            or 0.0,
                            format="%.1f",
                            precision=1,
                            min=0,
                            step=0.1,
                        ).classes("w-full"),
                        lambda value: on_field_change(
                            index, "notgroschen_inflation_rate_pct", value
                        ),
                    )
            if asset_type == AssetType.BAV:
                with ui.column().classes("w-full gap-2"):
                    ui.select(
                        options={
                            BAVStrategy.TRANSFER.value: t(
                                "asset.bav_transfer"
                            ),
                            BAVStrategy.INCOME.value: t("asset.bav_income"),
                        },
                        value=row.get(
                            "bav_strategy",
                            BAVStrategy.TRANSFER.value,
                        ),
                        label=t("asset.bav_mode"),
                        on_change=lambda e, i=index: on_field_change(
                            i,
                            "bav_strategy",
                            e.value,
                        ),
                    ).classes("w-full")
                    if row.get("bav_strategy") == (BAVStrategy.TRANSFER.value):
                        with ui.row().classes("w-full gap-2"):
                            _commit_on_enter(
                                ui.number(
                                    label=t("asset.bav_retirement_age"),
                                    value=row.get(
                                        "bav_retirement_age",
                                        67,
                                    ),
                                    format="%.0f",
                                    precision=0,
                                    min=0,
                                    step=1,
                                ).classes("w-32"),
                                lambda value: on_field_change(
                                    index, "bav_retirement_age", value
                                ),
                            )
                            _commit_on_enter(
                                ui.number(
                                    label=t("asset.etf_share"),
                                    value=row.get(
                                        "bav_transfer_etf_ratio_pct",
                                        50.0,
                                    ),
                                    format="%.0f",
                                    precision=0,
                                    min=0,
                                    max=100,
                                    step=5,
                                ).classes("w-28"),
                                lambda value: on_field_change(
                                    index, "bav_transfer_etf_ratio_pct", value
                                ),
                            )
                    elif row.get("bav_strategy") == (BAVStrategy.INCOME.value):
                        _commit_on_enter(
                            ui.number(
                                label=t("asset.bav_retirement_age"),
                                value=row.get(
                                    "bav_retirement_age",
                                    67,
                                ),
                                format="%.0f",
                                precision=0,
                                min=0,
                                step=1,
                            ).classes("w-32"),
                            lambda value: on_field_change(
                                index, "bav_retirement_age", value
                            ),
                        )
    return None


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
    average_inflation_rate_slider: ui.slider
    debt_interest_rate: ui.number
    withdrawal_input: ui.number
    annual_income: ui.number
    annual_salary_growth: ui.number
    state_pension_current_monthly_amount: ui.number
    state_pension_growth_display: ui.label
    state_pension_penalty_display: ui.label
    state_pension_achieved_display: ui.label
    state_pension_start_age: ui.number
    state_pension_adjustment_rate: ui.number
    state_pension_adjustment_rate_slider: ui.slider
    assets_container: ui.column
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
        self.run_immediate()

    def _saver_ages(self) -> tuple[int, int]:
        """Return the entered current age and retirement age in months."""
        return (
            int(self.current_age_years.value or 0) * 12
            + int(self.current_age_months.value or 0),
            int(self.retirement_age.value or 0) * 12,
        )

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
        for slider, value in (
            (
                self.average_inflation_rate_slider,
                profile["average_inflation_rate_slider"],
            ),
            (
                self.state_pension_adjustment_rate_slider,
                withdrawal["state_pension_adjustment_rate_slider"],
            ),
        ):
            slider.value = value
            slider.update()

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
        """Render the asset input rows."""
        self.assets_container.clear()
        self._age_dependent_notes.clear()
        for index, row in enumerate(self.asset_rows):
            with self.assets_container:
                refresh = _render_asset_row(
                    index,
                    row,
                    self.update_asset_row,
                    self.remove_asset_row,
                    self.t,
                    self._saver_ages,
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
        profile = UserProfile(
            current_age_years=int(self.current_age_years.value or 0),
            current_age_months=int(self.current_age_months.value or 0),
            retirement_age=int(self.retirement_age.value or 0),
            end_age=int(self.end_age.value or 0),
            currency=str(self.currency.value or "EUR"),
            average_inflation_rate=float(
                self.average_inflation_rate.value or 0.0
            )
            / 100,
            debt_interest_rate=float(self.debt_interest_rate.value or 0.0)
            / 100,
            average_inflation_rate_slider=float(
                self.average_inflation_rate_slider.value or 0.0
            ),
        )
        assets = self.build_assets()
        monthly_growth = estimate_monthly_growth_per_working_year(
            float(self.annual_income.value or 0), get_config().drv
        )
        withdrawal = WithdrawalPlan(
            monthly_withdrawal=float(self.withdrawal_input.value or 0),
            state_pension=StatePension(
                current_monthly_amount=float(
                    self.state_pension_current_monthly_amount.value or 0
                ),
                monthly_growth_per_working_year=float(monthly_growth),
                salary_growth_rate=float(
                    self.annual_salary_growth.value or 0.0
                )
                / 100,
                start_age=int(self.state_pension_start_age.value or 67),
                adjustment_rate=float(
                    self.state_pension_adjustment_rate.value or 0.0
                )
                / 100,
                adjustment_rate_slider=float(
                    self.state_pension_adjustment_rate_slider.value or 0.0
                ),
            ),
        )
        return profile, assets, withdrawal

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
            net_pension = estimate_pension_at_start(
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
                amount=_format_currency(net_pension, profile.currency),
                years=years_remaining,
                ret=profile.retirement_age,
            )
            self.state_pension_achieved_display.update()

            df = forecast_wealth(
                profile=profile,
                assets=assets,
                withdrawal=withdrawal,
            )
            scenario = _scenario_total(profile, assets, withdrawal)
        except OverflowError:
            ui.notify(self.t("notify.values_too_large"), type="negative")
            return
        except (ValueError, KeyError) as error:
            ui.notify(str(error), type="negative")
            return

        display_df = _yearly_display_frame(df)
        age_labels = [
            f"{int(age)}" for age in display_df["age_years"].tolist()
        ]
        rounded = display_df.copy()
        rounded["age"] = age_labels
        numeric_columns = rounded.select_dtypes(include="number").columns
        rounded[numeric_columns] = (
            rounded[numeric_columns].round(0).astype(int)
        )

        asset_columns = _asset_value_columns(assets)
        self.table.columns = _forecast_table_columns(
            asset_columns,
            self.t,
            has_depot_subsidy=DEPOT_SUBSIDY_COLUMN in display_df,
        )
        self.table.rows = rounded.to_dict(orient="records")
        self.table.update()

        self.chart.options["xAxis"]["data"] = age_labels
        series = _chart_series(rounded, asset_columns, self.log_scale)
        if scenario is not None:
            series = _add_scenario_band(
                series,
                _yearly_scenario_band(df["total"], scenario, display_df),
                self.t,
                self.log_scale,
            )
        self.chart.options["series"] = series
        self.chart.options["tooltip"] = _chart_tooltip(
            has_scenario=scenario is not None
        )
        self.chart.update()

        final_total = float(df["total"].iloc[-1])
        self.summary_label.text = self.t("forecast.total").format(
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
        self._refresh_retirement_answers((profile, assets, withdrawal))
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
        monthly_growth = estimate_monthly_growth_per_working_year(
            float(self.annual_income.value or 0), get_config().drv
        )
        return {
            "language": self.language,
            "color_scheme": self.color_scheme.value,
            "log_scale": self.log_scale,
            "assets": [_normalize_asset_row(row) for row in self.asset_rows],
            "profile": {
                "current_age_years": int(self.current_age_years.value or 0),
                "current_age_months": int(self.current_age_months.value or 0),
                "retirement_age": int(self.retirement_age.value or 0),
                "end_age": int(self.end_age.value or 0),
                "currency": str(self.currency.value or "EUR"),
                "average_inflation_rate_pct": float(
                    self.average_inflation_rate.value or 0.0
                ),
                "average_inflation_rate_slider": float(
                    self.average_inflation_rate_slider.value or 0.0
                ),
                "debt_interest_rate_pct": float(
                    self.debt_interest_rate.value or 0.0
                ),
                "annual_income": float(self.annual_income.value or 0),
                "annual_salary_growth_pct": float(
                    self.annual_salary_growth.value or 0.0
                ),
            },
            "withdrawal": {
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
                "state_pension_adjustment_rate_slider": float(
                    self.state_pension_adjustment_rate_slider.value or 0.0
                ),
            },
        }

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
                        _panel_header(
                            self.t("profile.section"),
                            self.t("panel.profile.help"),
                        )
                        with ui.grid(columns=2).classes("w-full gap-3"):
                            self.current_age_years = _commit_on_enter(
                                ui.number(
                                    label=self.t("profile.current_age_years"),
                                    value=profile_state["current_age_years"],
                                    format="%.0f",
                                    precision=0,
                                ),
                                self._commit_profile_edit,
                            )
                            self.current_age_months = _commit_on_enter(
                                ui.number(
                                    label=self.t("profile.current_age_months"),
                                    value=profile_state["current_age_months"],
                                    format="%.0f",
                                    precision=0,
                                    min=0,
                                    max=11,
                                ),
                                self._commit_profile_edit,
                            )
                            self.retirement_age = _commit_on_enter(
                                ui.number(
                                    label=self.t("profile.retirement_age"),
                                    value=profile_state["retirement_age"],
                                    format="%.0f",
                                    precision=0,
                                ),
                                self._commit_profile_edit,
                            )
                            self.end_age = _commit_on_enter(
                                ui.number(
                                    label=self.t("profile.end_age"),
                                    value=profile_state["end_age"],
                                    format="%.0f",
                                    precision=0,
                                ),
                                self._commit_profile_edit,
                            )
                            self.currency = _commit_on_enter(
                                ui.input(
                                    label=self.t("profile.currency"),
                                    value=profile_state["currency"],
                                ),
                                self._commit_profile_edit,
                            )
                            self.withdrawal_input = _commit_on_enter(
                                ui.number(
                                    label=self.t("profile.monthly_withdrawal"),
                                    value=withdrawal_state[
                                        "monthly_withdrawal"
                                    ],
                                    format="%.0f",
                                    precision=0,
                                    min=0,
                                    step=50,
                                ),
                                self._commit_profile_edit,
                            )
                            self.average_inflation_rate = _commit_on_enter(
                                ui.number(
                                    label=self.t("profile.inflation"),
                                    value=profile_state[
                                        "average_inflation_rate_pct"
                                    ],
                                    format="%.2f",
                                    precision=2,
                                    min=-99.9,
                                    step=0.1,
                                ),
                                self._commit_profile_edit,
                            )
                            (
                                self.average_inflation_rate_slider,
                                refresh_inflation,
                            ) = _scenario_slider(
                                profile_state["average_inflation_rate_slider"],
                                lambda: self.average_inflation_rate.value,
                                self._commit_profile_edit,
                                self.t("profile.inflation"),
                                2,
                                self.t,
                            )
                            self.average_inflation_rate.on_value_change(
                                lambda _: refresh_inflation()
                            )
                            self.debt_interest_rate = _commit_on_enter(
                                ui.number(
                                    label=self.t("profile.debt_interest"),
                                    value=profile_state[
                                        "debt_interest_rate_pct"
                                    ],
                                    format="%.2f",
                                    precision=2,
                                    min=0,
                                    step=0.1,
                                ),
                                self._commit_profile_edit,
                            )

                    with ui.card().classes(
                        "w-full p-3 fev-section"
                    ) as pension_card:
                        _panel_header(
                            self.t("pension.section"),
                            self.t("panel.pension.help"),
                        )
                        with ui.grid(columns=2).classes("w-full gap-3"):
                            self.annual_income = _commit_on_enter(
                                ui.number(
                                    label=self.t("pension.annual_income"),
                                    value=profile_state.get(
                                        "annual_income", 50000.0
                                    ),
                                    format="%.0f",
                                    precision=0,
                                    min=0,
                                    step=1000,
                                ),
                                self._commit_profile_edit,
                            )
                            self.annual_salary_growth = _commit_on_enter(
                                ui.number(
                                    label=self.t("pension.salary_growth"),
                                    value=profile_state.get(
                                        "annual_salary_growth_pct", 0.5
                                    ),
                                    format="%.1f",
                                    precision=1,
                                    min=_MIN_ANNUAL_RATE_PCT,
                                    step=0.1,
                                ),
                                self._commit_profile_edit,
                            )
                            self.state_pension_current_monthly_amount = _commit_on_enter(
                                ui.number(
                                    label=self.t("pension.now_monthly"),
                                    value=withdrawal_state[
                                        "state_pension_current_monthly_amount"
                                    ],
                                    format="%.0f",
                                    precision=0,
                                    min=0,
                                    step=50,
                                ),
                                self._commit_profile_edit,
                            )
                            self.state_pension_growth_display = ui.label(
                                _format_currency(
                                    withdrawal_state[
                                        "state_pension_growth_per_working_year"
                                    ],
                                    profile_state["currency"],
                                )
                                + self.t("common.pm_suffix")
                            )
                            self.state_pension_start_age = _commit_on_enter(
                                ui.number(
                                    label=self.t("pension.start_age"),
                                    value=withdrawal_state[
                                        "state_pension_start_age"
                                    ],
                                    format="%.0f",
                                    precision=0,
                                    min=63,
                                    max=67,
                                    step=1,
                                ),
                                self._commit_profile_edit,
                            )
                            # Read-only: estimated early-retirement penalty.
                            self.state_pension_penalty_display = ui.label("")
                            self.state_pension_adjustment_rate = (
                                _commit_on_enter(
                                    ui.number(
                                        label=self.t(
                                            "pension.adjustment_rate"
                                        ),
                                        value=withdrawal_state[
                                            "state_pension_adjustment_rate_pct"
                                        ],
                                        format="%.2f",
                                        precision=2,
                                        min=-99.9,
                                        step=0.1,
                                    ),
                                    self._commit_profile_edit,
                                )
                            )
                            (
                                self.state_pension_adjustment_rate_slider,
                                refresh_adjustment,
                            ) = _scenario_slider(
                                withdrawal_state[
                                    "state_pension_adjustment_rate_slider"
                                ],
                                lambda: (
                                    self.state_pension_adjustment_rate.value
                                ),
                                self._commit_profile_edit,
                                self.t("pension.adjustment_rate"),
                                2,
                                self.t,
                            )
                            self.state_pension_adjustment_rate.on_value_change(
                                lambda _: refresh_adjustment()
                            )
                            # Read-only: total achieved monthly pension.
                            self.state_pension_achieved_display = ui.label(
                                ""
                            ).classes("col-span-2")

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

                        self.assets_container = ui.column().classes(
                            "w-full gap-2"
                        )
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
                            self.log_scale_toggle = ui.switch(
                                self.t("chart.log_scale"),
                                value=self.log_scale,
                                on_change=lambda e: self.set_log_scale(
                                    e.value
                                ),
                            ).props("dense")
                        self._build_retirement_answers()
                        # Tight margins keep the age axis in view on laptops.
                        ui.label(self.t("disclaimer.notice")).classes(
                            "text-xs fev-muted -my-2"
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
                (self.t("forecast.table"), "table_rows", table_section),
            ],
        )

        self.run_forecast()
        self._show_load_notices()


def build_wealth_page() -> None:
    """Construct the wealth forecast page and bind its update logic."""
    _WealthPage().build()
