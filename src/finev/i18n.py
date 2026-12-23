"""User-interface internationalization (i18n) for the wealth forecast app.

A pure translation catalog and lookup helpers with no NiceGUI dependency, so the
translation behaviour can be unit-tested without rendering a page. The NiceGUI
layer (:mod:`finev.ui`) resolves the active language to a translator callable via
:func:`make_translator` and looks up user-facing strings by key.

Two languages are supported: English (``"en"``, the default) and German
(``"de"``). Lookups fall back to English and then to the raw key, so a missing
translation degrades gracefully rather than raising.
"""

from __future__ import annotations

from collections.abc import Callable

#: The default language used on first load and whenever an unknown language code
#: is requested.
DEFAULT_LANGUAGE = "en"

#: Human-readable display names for each supported language, keyed by code.
LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "de": "Deutsch",
}

#: Short labels for the navbar toggle, keyed by language code.
LANGUAGE_TOGGLE_LABELS: dict[str, str] = {
    "en": "EN",
    "de": "DE",
}

#: Translation catalog: ``{language_code: {key: text}}``. English is the
#: canonical, complete catalog; every key present in English should also be
#: present in German.
TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        # Navbar
        "nav.product": "Wealth Forecast",
        "nav.sections": "Sections",
        "nav.file": "File",
        "nav.export": "Export",
        "nav.about": "About",
        "nav.language": "Language",
        "nav.color_scheme": "Color scheme",
        "chart.log_scale": "Log scale",
        "color.auto": "System",
        "color.light": "Light",
        "color.dark": "Dark",
        # File / profiles dialog
        "file.title": "Profiles",
        "file.description": (
            "Save the current settings under a name (e.g. one per person) "
            "and switch between them."
        ),
        "file.profile_name": "Profile name",
        "file.save": "Save",
        "file.saved_profiles": "Saved profiles",
        "file.load": "Load",
        "file.delete": "Delete",
        # About dialog
        "about.app_name": "Financial Escape Velocity",
        "about.close": "Close",
        # Disclaimer: short notice by the forecast, longer text in About
        "disclaimer.notice": (
            "For information only, not financial, tax or legal advice. "
            "No guarantee of correctness. Use at your own risk."
        ),
        "disclaimer.about": (
            "This app is a private planning aid. The forecasts rest on your "
            "inputs and on simplified assumptions about returns, inflation, "
            "taxes and pensions, and actual results will differ. There is no "
            "guarantee that the calculations are correct, complete, up to "
            "date or suitable for your purpose. They are not financial, tax "
            "or legal advice. You use the app and its results at your own "
            "risk."
        ),
        # Asset rows
        "asset.name": "Name",
        "asset.type": "Type",
        "asset.gross_amount": "Gross amount",
        "asset.age_at_receipt": "Age at receipt",
        "asset.relationship": "Relationship",
        "asset.current_value": "Current value",
        "asset.unrealized_gains": "Unrealized gains",
        "asset.annual_gain": "Annual gain (%)",
        "rate.scenario": "Scenario: {rate}",
        "rate.slider": "{rate}: scenario slider",
        "rate.reset": "{rate}: reset the scenario value",
        "rate.reset_label": "Reset",
        "tile.reset_scenario": "Reset scenario",
        "tile.reset_scenario_name": "{tile}: reset scenario",
        "asset.monthly_contribution": "Monthly contribution",
        "asset.contribution_growth": "Annual contribution change (%)",
        "asset.notgroschen": "Emergency fund (Notgroschen)",
        "asset.notgroschen_keep_inflation": (
            "Raise the buffer amount with inflation"
        ),
        "asset.notgroschen_inflation": "Increase of the amount (% p.a.)",
        "asset.notgroschen_target": "Buffer amount",
        "asset.notgroschen_note": (
            "Exactly this amount is protected. Everything above it is spent "
            "like other Cash, before any ETF. 0 keeps nothing."
        ),
        "asset.bav_payout": "Payout phase",
        "asset.bav_payout_option": "Payout",
        "asset.bav_monthly": "Monthly until {end}",
        "asset.bav_lump_sum": "All at once",
        "asset.bav_retirement_age": "bAV retirement age",
        "asset.bav_payout_end_age": "Payout ends at age",
        "asset.bav_payout_help": (
            "The payout starts at the bAV retirement age, also if you "
            "retire later. Monthly: the balance is divided by the months "
            "left until the end age. This is recalculated every year, the "
            "rest keeps earning, and nothing is left at the end age. All at "
            "once: the whole balance is paid out in the first month. The "
            "monthly payout covers your monthly withdrawal first. The rest, "
            "or all of a payout at once after its tax, repays "
            "debt and is then invested in your ETF (in Cash if you have no "
            "ETF). Nothing else can use the bAV: living costs that nothing "
            "covers before the payout are borrowed. The whole payout is "
            "taxed as income, not only the gains, with your other income of "
            "that year. So all at once usually costs more tax. In the "
            "health and care insurance, a payout at once counts for ten "
            "years, with 1/120 in each month. The tax is too high if you "
            "paid in from taxed income."
        ),
        "asset.bav_note_running": (
            "The payout starts in the first month of the forecast, because "
            "you have already reached the bAV retirement age."
        ),
        "asset.bav_note_ended": (
            "You have already reached the end age, so the whole balance is "
            "paid out at once in the first month of the forecast."
        ),
        "asset.vbl_input": "Input",
        "asset.vbl_points_option": "Versorgungspunkte",
        "asset.vbl_euro_option": "Monthly pension (€)",
        "asset.vbl_monthly_pension": "Monthly pension (€, gross)",
        "asset.vbl_points_label": "Versorgungspunkte",
        "asset.vbl_still_working": "Still in public service (1 point/year)",
        "asset.vbl_start_age": "Pension start age",
        "asset.investment_kind": "Investment kind",
        "asset.investment_one_time": "One-time purchase",
        "asset.investment_long_term": "Financed purchase (loan)",
        "asset.investment_amount": "Purchase price",
        "asset.investment_age": "Age at purchase",
        "asset.investment_interest": "Loan interest (% p.a.)",
        "asset.investment_monthly_payment": "Monthly repayment",
        "asset.type_part_time_income": "Part-time income",
        "asset.job_start_age": "Start age",
        "asset.job_end_age": "End age",
        "asset.job_gross_monthly_income": "Monthly gross income",
        "asset.avd_children": "Children with Kindergeld",
        "asset.avd_child_benefit_end_age": "Your age when Kindergeld ends",
        "asset.avd_contribute_after_retirement": (
            "Keep paying in after early retirement"
        ),
        "asset.avd_contribute_note_off": (
            "Contributions stop when you retire at {retirement}. Turn this on "
            "to keep paying in from your Cash and ETF until the payout starts "
            "at {start}."
        ),
        "asset.avd_contribute_note_off_retired": (
            "Contributions have stopped because you are retired. Turn this on "
            "to keep paying in from your Cash and ETF until the payout starts "
            "at {start}."
        ),
        "asset.avd_contribute_note_on": (
            "From retirement until the payout starts at {start}, the "
            "contribution comes out of your Cash first, then your ETF. "
            "Living costs and "
            "debt go first, and selling ETF shares costs tax. Nothing is "
            "paid in while you have debt, and less if the money runs short. "
            "The forecast assumes that the state subsidy continues. The "
            "subsidy generally requires eligibility, for example compulsory "
            "pension insurance, so the result can be too high."
        ),
        "asset.avd_contribute_note_unused": (
            "No effect with your current ages: this only matters between an "
            "early retirement and the payout start at {start}."
        ),
        "asset.avd_payout_option": "Payout",
        "asset.avd_payout_monthly": "Monthly payout only",
        "asset.avd_payout_lump_sum": (
            "One-time payment plus smaller monthly payout"
        ),
        "asset.avd_lump_sum_note": (
            "After tax, the one-time payment first repays any debt. The rest "
            "goes into your ETF in the same month and keeps earning there "
            "(into Cash if you have no ETF)."
        ),
        "asset.avd_lump_sum_ratio": "One-time payment (%, max. {lump_max})",
        "asset.avd_payout_start_age": "Payout start age ({start_min} to {start_max})",
        "asset.avd_payout_end_age": "Payout plan ends at age (min. {end_min})",
        "asset.avd_note": (
            "First year: {paid} EUR paid in, {allowance} EUR allowance into "
            "the depot, {refund}."
        ),
        "asset.avd_note_refund": "about {refund} EUR tax refund to you",
        "asset.avd_note_no_refund": "no tax refund on top of the allowance",
        "asset.avd_note_no_contributions": (
            "Nothing is paid in, because retirement or the payout start is "
            "already reached."
        ),
        "asset.avd_note_child_age_missing": (
            "The child allowance counts in every year until you enter your "
            "age when Kindergeld ends."
        ),
        "asset.avd_note_child_age_reached": (
            "No child allowance is counted, because you have already reached "
            "the age when Kindergeld ends."
        ),
        "asset.avd_note_capped": (
            "From forecast year {year} on, the contribution stays at the "
            "legal maximum of {cap} EUR a year."
        ),
        "asset.avd_note_too_high": (
            "The law allows at most {cap} EUR a year in own contributions."
        ),
        "asset.avd_subsidy": "State subsidy",
        "asset.avd_payout": "Payout phase",
        "asset.avd_subsidy_help": (
            "Available from 2027 if you are eligible, for example as an "
            "employee in the statutory pension insurance, a civil servant "
            "or self-employed. From {minimum} EUR a year the state adds "
            "{rate_1}% on the first {tier_1} EUR and {rate_2}% up to "
            "{tier_2} EUR, up to {child} EUR per child, and once {bonus} "
            "EUR if you start before age {bonus_age}. The contract takes at "
            "most {cap} EUR a year. If the deduction from your taxable "
            "income saves more tax than the allowance, the forecast adds "
            "the difference as a tax refund. It is paid to you, so it goes "
            "to your other assets. The depot is locked until the payout "
            "starts."
        ),
        "asset.avd_payout_help": (
            "The monthly payout is recalculated every year and uses up the "
            "depot by the end age. With the second option, up to "
            "{lump_max}% is paid out at once at the start. If you are "
            "already past the payout start age, the payout counts as "
            "running and the one-time payment is skipped; choose a later "
            "start age if yours has not begun. Payouts are taxed as income, "
            "with your other income of the year. A one-time payment usually "
            "costs more tax, because that much income in a single year has "
            "a higher rate. The monthly payout covers your monthly "
            "withdrawal first; the rest and the one-time payment go to "
            "your other assets. Not included: a lifelong "
            "annuity, early withdrawal and inheriting the depot."
        ),
        # Inheritance relationship options
        "inheritance.rel.ehegatte": "Spouse / partner (I, €500k)",
        "inheritance.rel.kind": "Child / stepchild (I, €400k)",
        "inheritance.rel.enkel": "Grandchild (I, €200k)",
        "inheritance.rel.elternteil": "Parent (I, €100k)",
        "inheritance.rel.klasse_ii": "Sibling / niece / nephew (II, €20k)",
        "inheritance.rel.klasse_iii": "Other (III, €20k)",
        # Profile card
        "profile.section": "Profile",
        "profile.current_age_years": "Current age (years)",
        "profile.current_age_months": "Current age (months)",
        "profile.retirement_age": "Retirement age",
        "profile.end_age": "End age",
        "profile.currency": "Currency",
        "profile.inflation": "Average inflation rate (%)",
        "profile.debt_interest": "Debt interest rate (%)",
        "profile.monthly_withdrawal": "Monthly withdrawal (net)",
        "profile.filing_status": "Income tax",
        "profile.filing_status_single": "Single",
        "profile.filing_status_married": "Married, taxed jointly",
        "profile.partner_income": "Partner: taxable income a year",
        "profile.has_children": "I have children (also grown-up)",
        # State pension card
        "pension.section": "State pension",
        "pension.annual_income": "Annual income",
        "pension.salary_growth": "Average annual salary increase (%)",
        "pension.now_monthly": "State pension now (monthly)",
        "pension.start_age": "State pension start age",
        "pension.adjustment_rate": "Annual pension adjustment (%)",
        "pension.no_penalty": "No early-retirement penalty",
        "pension.penalty": (
            "Estimated early-retirement penalty: -{amount} p.m. "
            "({pct} reduction)"
        ),
        "pension.achieved": (
            "Pension at age {age}: {amount} p.m. gross "
            "({years} working year(s) remaining, retiring at {ret})"
        ),
        "common.pm_suffix": " p.m.",
        # Assets card
        "assets.section": "Assets",
        "assets.defaults_note": (
            "Defaults: ETF 6.0% | bAV 2.0% | Cash 0.5% (annual)"
        ),
        "asset.include": "Include in forecast",
        "asset.delete": "Delete asset",
        "assets.add": "Add asset",
        "assets.reset": "Reset",
        # Forecast outputs
        "forecast.chart": "Forecast chart",
        "forecast.table": "Yearly table",
        "forecast.none": "No forecast yet.",
        "forecast.total": "Total at age {age}: {amount}",
        "forecast.total_todays_money": (
            "Total at age {age} in today's money: {amount}"
        ),
        "forecast.total_scenario": " (scenario: {scenario})",
        "chart.scenario": "{value} (scenario: {scenario})",
        # Who pays for the living costs, and the check of one year
        "cashflow.title": "Who pays for my living costs?",
        "cashflow.help": (
            "One bar per year of age in retirement, as a monthly average. "
            "The solid line is what you need: your net withdrawal with "
            "inflation, plus income tax, insurance and the tax on the ETF "
            "sale that pays for them. The dashed line is "
            "the net withdrawal alone. Income is used first, before tax: "
            "state pension, VBLklassik, monthly bAV payout, part-time income "
            "and monthly Altersvorsorgedepot payout. Your assets pay the "
            "rest, Cash first and then ETF, and what they cannot pay is "
            "borrowed. An inheritance or "
            "a payout at once is not in the bars: it repays debt and is "
            "then invested. Only without an ETF or Cash asset does it pay "
            "for a month. The ETF part of a bar is the full amount sold, "
            "with its tax. The tax on the interest of your Cash is withheld "
            "from that interest, so it is not in the bars. "
            "Income that is not needed is not in the "
            "bars: it repays debt or is invested. The chart uses your "
            "entered values, not the scenario. Click a bar or choose a year "
            "to see its numbers."
        ),
        "cashflow.todays_money": "In today's money",
        "cashflow.no_retirement": (
            "Nothing to show: the plan has no month in retirement."
        ),
        "cashflow.no_target": (
            "Nothing to show: the monthly withdrawal is 0 and nothing else "
            "has to be paid."
        ),
        "cashflow.year": "Year in detail",
        "cashflow.year_note": (
            "Click a bar in the chart above or choose a year."
        ),
        "cashflow.age": "Age {age}",
        "cashflow.age_month": "Age {age} ({months} month)",
        "cashflow.age_months": "Age {age} ({months} months)",
        "cashflow.target": "Net withdrawal",
        "cashflow.income_tax": "Income tax",
        "cashflow.social_insurance": "Health, care and social insurance",
        "cashflow.total_need": "Needed in total",
        "cashflow.state_pension": "State pension",
        "cashflow.vbl_pension": "VBLklassik",
        "cashflow.bav_payout": "bAV payout",
        "cashflow.part_time_income": "Part-time income",
        "cashflow.inheritance": "Inheritance",
        "cashflow.depot_payout": "Altersvorsorgedepot",
        "cashflow.from_etf": "ETF",
        "cashflow.from_cash": "Cash",
        "cashflow.borrowed": "Borrowed",
        "cashflow.from_assets": "From your assets",
        "cashflow.breakdown": "Living costs per month",
        "cashflow.breakdown_nominal": (
            "Monthly average, in the money of that year. Income before tax."
        ),
        "cashflow.breakdown_real": (
            "Monthly average, in today's money. Income before tax."
        ),
        "cashflow.not_retired": "No withdrawal before retirement.",
        "cashflow.extras": "In the same months",
        "cashflow.tax_rate": "Income tax in % of the gross income",
        "cashflow.sale_tax": "Tax on the ETF sale",
        "cashflow.surplus_invested": "Surplus income, invested",
        "cashflow.surplus_repaid": "Surplus income, used to repay debt",
        "cashflow.uninvested_income": "Surplus income, not invested",
        "cashflow.interest_tax": (
            "Already deducted from your Cash interest (tax)"
        ),
        "cashflow.one_time": "One-time payments of this year",
        "cashflow.one_time_note": (
            "Full amounts in the money of that year, not monthly averages. "
            "The tax rate of the year counts only the regular income."
        ),
        "cashflow.one_time_gross": "Amount before tax",
        "cashflow.one_time_tax": "Tax",
        "cashflow.one_time_net": "Amount after tax",
        "cashflow.one_time_repaid": "Used to repay debt",
        "cashflow.one_time_to_etf": "Invested in ETF",
        "cashflow.one_time_to_cash": "Invested in Cash",
        "cashflow.one_time_living_costs": "Used for living costs",
        "cashflow.one_time_uninvested": "Not invested",
        "cashflow.one_time_tax_inheritance": "The tax is the inheritance tax.",
        "cashflow.one_time_tax_payout": (
            "The tax is the additional income tax of that year caused by "
            "this payment."
        ),
        "cashflow.one_time_note_bav_payout": (
            "Where contributions to health and care insurance apply, they "
            "follow every month for ten years."
        ),
        "cashflow.one_time_note_depot_payout": (
            "This payment is free of health and care contributions if "
            "you have the compulsory insurance of pensioners. Voluntary "
            "members pay them every month for ten years."
        ),
        "cashflow.reconciliation": "Change of the total in this year",
        "cashflow.reconciliation_note": (
            "Whole year, always in the money of that year."
        ),
        "cashflow.opening": "Total at {years} years, {months} months",
        "cashflow.closing": "Total at {years} years, {months} months",
        "cashflow.change_contributions": "Contributions",
        "cashflow.change_income_received": "Income before tax",
        "cashflow.change_depot_subsidy": "State subsidy",
        "cashflow.change_growth": "Growth",
        "cashflow.change_target": "Net withdrawal",
        "cashflow.change_income_tax": "Income tax",
        "cashflow.change_one_time_tax": "Income tax on one-time payments",
        "cashflow.change_social_insurance": (
            "Health, care and social insurance"
        ),
        "cashflow.change_uninvested_income": "Surplus income, not invested",
        "cashflow.change_purchases": "Purchases (full price)",
        "cashflow.change_taxes_on_sales": "Tax on ETF sales",
        "cashflow.change_interest_tax": "Tax on Cash interest",
        "cashflow.change_loan_interest": "Loan interest",
        "cashflow.change_debt_interest": "Debt interest",
        "cashflow.change_debt_written_off": "Debt written off (insolvency)",
        "cashflow.check_ok": "Check passed. Difference: {difference}",
        "cashflow.check_failed": (
            "Check failed. Unexplained difference: {difference}"
        ),
        # Retirement age and withdrawal above the chart
        "retire.title": "When can I retire?",
        "retire.age": "Earliest retirement age",
        "retire.withdrawal": "Highest monthly withdrawal (net)",
        "retire.withdrawal_at": (
            "Highest monthly withdrawal (net) if you retire at {age}"
        ),
        "retire.pending": "Calculating ...",
        "retire.unavailable": "Not available for these inputs",
        "retire.no_age": "no age up to {end}",
        "retire.now": "{age} (right away)",
        "retire.no_withdrawal": "less than {amount}",
        "retire.no_limit": "{amount} or more",
        "retire.scenario": "/ {value}",
        "retire.scenario_difference": "/ {value} ({difference})",
        "retire.scenario_label": "Scenario:",
        "retire.scenario_note": (
            "Faded: the scenario of the sliders. First value: your inputs."
        ),
        "retire.fails_again": (
            "Later is not always better: at {age} you would have to borrow."
        ),
        "retire.help": (
            "One rule for both answers: until the end age, you never borrow "
            "money for your living costs, taxes and insurance. The "
            "withdrawal is what you have left after them. Your savings may "
            "be used up by then. The first answer uses the withdrawal you "
            "entered, the second the retirement age you entered, in today's "
            "money and rounded down to the nearest 10. Contributions run "
            "until the tested age, for a bAV at most until its payout "
            "starts. All other inputs stay the same, also the start ages of "
            "pensions. Debt from a purchase counts only if it leaves too "
            "little to live on. The buffer amount of a Notgroschen is never "
            "spent. This is no promise: real returns vary, and early losses "
            "hurt most. When a slider changes a rate, each answer also "
            "shows the scenario after a slash, faded, with the difference "
            "to your rates."
        ),
        # Forecast table columns
        "table.year": "Year",
        "table.age": "Age",
        "table.net_cashflow": "Net Cashflow p.a.",
        "table.taxes": "Taxes p.a.",
        "table.social_insurance": "Social insurance p.a.",
        "table.depot_subsidy": "State subsidy p.a.",
        # Notifications
        "notify.clear_cache_fail": "Failed to clear cached state: {error}",
        "notify.save_profile_fail": "Failed to save profile: {error}",
        "notify.save_profile_ok": "Saved profile '{name}'.",
        "notify.select_to_load": "Select a profile to load.",
        "notify.load_profile_fail": "Failed to load profile '{name}': {error}",
        "notify.load_profile_ok": "Loaded profile '{name}'.",
        "notify.select_to_delete": "Select a profile to delete.",
        "notify.delete_profile_fail": (
            "Failed to delete profile '{name}': {error}"
        ),
        "notify.delete_profile_ok": "Deleted profile '{name}'.",
        "notify.load_cache_fail": (
            "Failed to load the autosaved inputs: {error}. "
            "The app uses the default values."
        ),
        "notify.cache_kept": "The damaged file was kept as {path}.",
        "notify.cache_not_kept": (
            "A copy of the damaged file could not be kept: {error}."
        ),
        "notify.cache_unreadable": (
            "The autosaved inputs could not be read: {error}. "
            "The app uses the default values."
        ),
        "notify.autosave_off": (
            "Autosave is off on this page, so your file is not changed. "
            "Solve the problem and reload the page."
        ),
        "notify.uninvested_income": (
            "From age {age}, you have more income than you need, and there is "
            "no asset to receive it, so it is missing in the forecast. Please "
            "create an ETF or Cash asset. A Notgroschen does not count."
        ),
        "notify.values_too_large": (
            "The forecast cannot be calculated: an age, amount or rate is "
            "too large."
        ),
        "notify.save_cache_fail": "Failed to save cached state: {error}",
        "notify.language_persist_fail": (
            "Failed to save language preference: {error}"
        ),
        "notify.color_scheme_persist_fail": (
            "Failed to save color scheme preference: {error}"
        ),
        # Panel help (one ? icon per input panel, replacing per-field tooltips)
        "panel.profile.help": (
            "Your personal and economic assumptions: current age, the age "
            "you retire and the age the projection ends, the display "
            "currency, expected average inflation, the interest charged if "
            "wealth goes negative, and the monthly amount you want to have "
            "left in retirement, after income tax, health and care "
            "insurance. The app calculates these charges from your income "
            "of each year and adds them. It assumes statutory insurance, "
            "also before your state pension starts. A married couple is "
            "taxed jointly: enter the taxable income of your partner in "
            "today's money. Only the tax that your own income adds is "
            "counted. The slider next to the inflation sets the inflation "
            "of the scenario in the chart: inflation * (1 + slider)."
        ),
        "panel.chart.help": (
            "The lines use the rates you entered. Each rate has a slider "
            "from -1 to +1 that sets its rate in a scenario: rate * (1 + "
            "slider), so 6% with 0.5 gives 9%. The shaded area lies between "
            "your total and the total of the scenario, with all sliders at "
            "once and for the whole time. It appears as soon as a slider "
            "changes a rate. The scenario says nothing about how likely a "
            "result is. In today's money divides the lines by the rise of "
            "prices since today, at your inflation rate, and the scenario "
            "by that at its own inflation rate."
        ),
        "panel.pension.help": (
            "German state pension (DRV) inputs: your current gross annual "
            "income and the monthly pension you have already earned in "
            "today's money, plus the age you start drawing it. The average "
            "annual salary increase makes later working years earn more "
            "pension than earlier ones. The annual pension adjustment grows "
            "the pension over time independently of price inflation; when "
            "it is below your inflation rate, the pension loses real value. "
            "Its slider sets the adjustment of the scenario in the chart. "
            "The read-only lines show the projected growth per working "
            "year, any early-start penalty, and the resulting achieved "
            "monthly pension before tax and insurance."
        ),
        "panel.assets.help": (
            "Your wealth building blocks. Add ETF, bAV (occupational "
            "pension), Cash, Inheritance, VBLklassik, Investment, "
            "Altersvorsorgedepot or Part-time income entries; each type "
            "shows only the fields relevant to it. An investment is a "
            "planned purchase at a given age, paid in one go or financed by "
            "a loan you repay monthly; it is paid out of your assets, and "
            "what you buy is not tracked as wealth. A part-time income is "
            "entered before taxes, in today's money, and rises with "
            "inflation. It is paid until the month before the end age. In "
            "retirement it covers your living costs first, and the rest is "
            "invested. Use the eye icon to include or exclude an asset for "
            "what-if scenarios. The annual contribution change adapts the "
            "monthly contribution once per forecast year (e.g. to keep pace "
            "with inflation); it may be negative, but a contribution never "
            "drops below zero. The slider next to the annual gain sets the "
            "gain of the scenario in the chart. Enter gains before tax: "
            "interest on Cash is taxed when it is earned, gains of an ETF "
            "when it is sold. Both share the saver's allowance of 1,000 EUR "
            "a year. A Cash asset marked as a "
            "Notgroschen protects exactly its buffer amount: what the "
            "account holds above it is spent like other Cash, and 0 keeps "
            "nothing. All payments use Cash first, then your ETFs. In "
            "retirement a shortfall is refilled from your ETFs at the last "
            "monthly contribution. You choose whether the buffer amount "
            "stays fixed or grows at a yearly rate from today on."
        ),
    },
    "de": {
        # Navbar
        "nav.product": "Vermögensprognose",
        "nav.sections": "Abschnitte",
        "nav.file": "Datei",
        "nav.export": "Export",
        "nav.about": "Über",
        "nav.language": "Sprache",
        "nav.color_scheme": "Farbschema",
        "chart.log_scale": "Log-Skala",
        "color.auto": "System",
        "color.light": "Hell",
        "color.dark": "Dunkel",
        # File / profiles dialog
        "file.title": "Profile",
        "file.description": (
            "Speichere die aktuellen Einstellungen unter einem Namen "
            "(z. B. eines pro Person) und wechsle zwischen ihnen."
        ),
        "file.profile_name": "Profilname",
        "file.save": "Speichern",
        "file.saved_profiles": "Gespeicherte Profile",
        "file.load": "Laden",
        "file.delete": "Löschen",
        # About dialog
        "about.app_name": "Financial Escape Velocity",
        "about.close": "Schließen",
        # Disclaimer: short notice by the forecast, longer text in About
        "disclaimer.notice": (
            "Nur zur Information, keine Anlage-, Steuer- oder "
            "Rechtsberatung. Alle Angaben ohne Gewähr, Nutzung auf eigene "
            "Gefahr."
        ),
        "disclaimer.about": (
            "Diese App ist eine private Planungshilfe. Die Prognosen beruhen "
            "auf deinen Eingaben und auf vereinfachten Annahmen zu Renditen, "
            "Inflation, Steuern und Renten, die tatsächliche Entwicklung "
            "wird abweichen. Es gibt keine Gewähr, dass die Berechnungen "
            "richtig, vollständig, aktuell oder für deinen Zweck geeignet "
            "sind. Sie sind keine Anlage-, Steuer- oder Rechtsberatung. Du "
            "nutzt die App und ihre Ergebnisse auf eigene Gefahr."
        ),
        # Asset rows
        "asset.name": "Name",
        "asset.type": "Typ",
        "asset.gross_amount": "Bruttobetrag",
        "asset.age_at_receipt": "Alter bei Erhalt",
        "asset.relationship": "Verwandtschaft",
        "asset.current_value": "Aktueller Wert",
        "asset.unrealized_gains": "Nicht realisierte Gewinne",
        "asset.annual_gain": "Jährliche Rendite (%)",
        "rate.scenario": "Szenario: {rate}",
        "rate.slider": "{rate}: Schieberegler für das Szenario",
        "rate.reset": "{rate}: Szenariowert zurücksetzen",
        "rate.reset_label": "Zurücksetzen",
        "tile.reset_scenario": "Szenario zurücksetzen",
        "tile.reset_scenario_name": "{tile}: Szenario zurücksetzen",
        "asset.monthly_contribution": "Monatlicher Beitrag",
        "asset.contribution_growth": "Jährliche Beitragsanpassung (%)",
        "asset.notgroschen": "Notgroschen (Sicherheitspuffer)",
        "asset.notgroschen_keep_inflation": (
            "Pufferbetrag mit der Inflation erhöhen"
        ),
        "asset.notgroschen_inflation": "Erhöhung des Betrags (% p. a.)",
        "asset.notgroschen_target": "Pufferbetrag",
        "asset.notgroschen_note": (
            "Genau dieser Betrag ist geschützt. Alles darüber wird wie "
            "anderes Cash ausgegeben, vor jedem ETF. Bei 0 bleibt nichts "
            "erhalten."
        ),
        "asset.bav_payout": "Auszahlungsphase",
        "asset.bav_payout_option": "Auszahlung",
        "asset.bav_monthly": "Monatlich bis {end}",
        "asset.bav_lump_sum": "Alles auf einmal",
        "asset.bav_retirement_age": "bAV-Renteneintrittsalter",
        "asset.bav_payout_end_age": "Auszahlung bis Alter",
        "asset.bav_payout_help": (
            "Die Auszahlung beginnt mit dem bAV-Renteneintrittsalter, auch "
            "wenn du später in Rente gehst. Monatlich: Das Guthaben wird "
            "durch die Monate bis zum Endalter geteilt. Das wird jedes Jahr "
            "neu berechnet, der Rest erwirtschaftet weiter Rendite, und "
            "beim Endalter ist nichts mehr übrig. Alles auf einmal: Das "
            "ganze Guthaben wird im ersten Monat ausgezahlt. Die monatliche "
            "Auszahlung deckt zuerst deine monatliche Entnahme. Der Rest, "
            "oder nach Steuern die ganze einmalige Auszahlung, tilgt "
            "Schulden und wird dann in deinem ETF angelegt (ohne ETF in "
            "Cash). Nichts anderes kann die bAV nutzen: "
            "Lebenshaltungskosten, die vor der Auszahlung nichts deckt, "
            "werden geliehen. Die ganze Auszahlung wird als Einkommen "
            "versteuert, nicht nur die Gewinne, zusammen mit deinen anderen "
            "Einkünften des Jahres. Alles auf einmal kostet deshalb meist "
            "mehr Steuern. In der Kranken- und Pflegeversicherung zählt "
            "eine einmalige Auszahlung zehn Jahre lang, mit 1/120 in jedem "
            "Monat. Die Steuer ist zu hoch, wenn du aus versteuertem "
            "Einkommen eingezahlt hast."
        ),
        "asset.bav_note_running": (
            "Die Auszahlung beginnt im ersten Monat der Prognose, weil du das "
            "bAV-Renteneintrittsalter schon erreicht hast."
        ),
        "asset.bav_note_ended": (
            "Du hast das Endalter schon erreicht. Deshalb wird das ganze "
            "Guthaben im ersten Monat der Prognose auf einmal ausgezahlt."
        ),
        "asset.vbl_input": "Eingabe",
        "asset.vbl_points_option": "Versorgungspunkte",
        "asset.vbl_euro_option": "Monatsrente (€)",
        "asset.vbl_monthly_pension": "Monatsrente (€, brutto)",
        "asset.vbl_points_label": "Versorgungspunkte",
        "asset.vbl_still_working": (
            "Noch im Öffentlichen Dienst (1 Punkt/Jahr)"
        ),
        "asset.vbl_start_age": "Rentenbeginn-Alter",
        "asset.investment_kind": "Art der Anschaffung",
        "asset.investment_one_time": "Einmalige Anschaffung",
        "asset.investment_long_term": "Finanzierte Anschaffung (Kredit)",
        "asset.investment_amount": "Kaufpreis",
        "asset.investment_age": "Alter beim Kauf",
        "asset.investment_interest": "Kreditzins (% p. a.)",
        "asset.investment_monthly_payment": "Monatliche Rate",
        "asset.type_part_time_income": "Teilzeiteinkommen",
        "asset.job_start_age": "Startalter",
        "asset.job_end_age": "Endalter",
        "asset.job_gross_monthly_income": "Monatseinkommen brutto",
        "asset.avd_children": "Kinder mit Kindergeld",
        "asset.avd_child_benefit_end_age": "Dein Alter am Kindergeld-Ende",
        "asset.avd_contribute_after_retirement": (
            "Nach frühem Ruhestand weiter einzahlen"
        ),
        "asset.avd_contribute_note_off": (
            "Die Beiträge enden mit deinem Ruhestand mit {retirement}. "
            "Schalte dies ein, um bis zum Auszahlungsbeginn mit {start} aus "
            "Cash und ETF weiter einzuzahlen."
        ),
        "asset.avd_contribute_note_off_retired": (
            "Die Beiträge haben geendet, weil du im Ruhestand bist. Schalte "
            "dies ein, um bis zum Auszahlungsbeginn mit {start} aus Cash und "
            "ETF weiter einzuzahlen."
        ),
        "asset.avd_contribute_note_on": (
            "Vom Ruhestand bis zum Auszahlungsbeginn mit {start} kommt der "
            "Beitrag zuerst aus deinem Cash, dann aus deinem ETF. "
            "Lebenshaltungskosten und "
            "Schulden gehen vor, und der Verkauf von ETF-Anteilen kostet "
            "Steuern. Solange du Schulden hast, wird nichts eingezahlt, und "
            "entsprechend weniger, wenn das Geld nicht reicht. Die Prognose "
            "nimmt an, dass die staatliche Förderung weiterläuft. Die "
            "Förderung setzt in der Regel eine Förderberechtigung voraus, "
            "zum Beispiel als Pflichtversicherte in der gesetzlichen "
            "Rentenversicherung. Das Ergebnis kann daher zu hoch sein."
        ),
        "asset.avd_contribute_note_unused": (
            "Mit deinen Altersangaben ohne Wirkung: Das zählt nur zwischen "
            "einem frühen Ruhestand und dem Auszahlungsbeginn mit {start}."
        ),
        "asset.avd_payout_option": "Auszahlung",
        "asset.avd_payout_monthly": "Nur monatliche Auszahlung",
        "asset.avd_payout_lump_sum": "Einmalzahlung plus kleinere Monatsrate",
        "asset.avd_lump_sum_note": (
            "Nach Steuern tilgt die Einmalzahlung zuerst Schulden. Der Rest "
            "fließt im selben Monat in deinen ETF und erwirtschaftet dort "
            "weiter Rendite (ohne ETF in Cash)."
        ),
        "asset.avd_lump_sum_ratio": "Einmalzahlung (%, max. {lump_max})",
        "asset.avd_payout_start_age": "Auszahlung ab Alter ({start_min} bis {start_max})",
        "asset.avd_payout_end_age": "Auszahlung bis Alter (ab {end_min})",
        "asset.avd_note": (
            "Erstes Jahr: {paid} EUR Eigenbeitrag, {allowance} EUR Zulagen "
            "ins Depot, {refund}."
        ),
        "asset.avd_note_refund": "etwa {refund} EUR Steuererstattung an dich",
        "asset.avd_note_no_refund": (
            "keine Steuererstattung über die Zulage hinaus"
        ),
        "asset.avd_note_no_contributions": (
            "Es wird nichts eingezahlt, weil Ruhestand oder "
            "Auszahlungsbeginn schon erreicht sind."
        ),
        "asset.avd_note_child_age_missing": (
            "Die Kinderzulage zählt in jedem Jahr, bis du dein Alter am "
            "Kindergeld-Ende einträgst."
        ),
        "asset.avd_note_child_age_reached": (
            "Es wird keine Kinderzulage gezählt, weil du dein Alter am "
            "Kindergeld-Ende schon erreicht hast."
        ),
        "asset.avd_note_capped": (
            "Ab Prognosejahr {year} bleibt der Beitrag beim gesetzlichen "
            "Höchstbetrag von {cap} EUR im Jahr."
        ),
        "asset.avd_note_too_high": (
            "Erlaubt sind höchstens {cap} EUR Eigenbeitrag im Jahr."
        ),
        "asset.avd_subsidy": "Staatliche Förderung",
        "asset.avd_payout": "Auszahlungsphase",
        "asset.avd_subsidy_help": (
            "Ab 2027 für Förderberechtigte, zum Beispiel Pflichtversicherte "
            "in der gesetzlichen Rentenversicherung, Beamtinnen und Beamte "
            "oder Selbstständige. Ab {minimum} EUR im Jahr gibt der Staat "
            "{rate_1} % auf die ersten {tier_1} EUR und {rate_2} % bis "
            "{tier_2} EUR dazu, bis zu {child} EUR je Kind und einmalig "
            "{bonus} EUR bei Beginn vor dem Alter von {bonus_age}. Der "
            "Vertrag nimmt höchstens {cap} EUR im Jahr an. Spart der Abzug "
            "von deinem Einkommen mehr Steuern als die Zulage bringt, zählt "
            "die Prognose den Unterschied als Steuererstattung. Sie geht an "
            "dich und damit in dein übriges Vermögen. Das Depot ist bis zum "
            "Auszahlungsbeginn gesperrt."
        ),
        "asset.avd_payout_help": (
            "Die Monatsrate wird jährlich neu berechnet und verbraucht das "
            "Depot bis zum Endalter. Bei der zweiten Option werden bis zu "
            "{lump_max} % zu Beginn auf einmal ausgezahlt. Hast du das "
            "Alter für den Auszahlungsbeginn schon überschritten, gilt die "
            "Auszahlung als laufend und die Einmalzahlung entfällt; wähle "
            "ein späteres Alter, wenn sie noch nicht begonnen hat. "
            "Auszahlungen werden als Einkommen versteuert, zusammen mit "
            "deinen anderen Einkünften des Jahres. Eine Einmalzahlung "
            "kostet meist mehr Steuern, weil für so viel Einkommen in einem "
            "Jahr ein höherer Satz gilt. Die Monatsrate deckt zuerst deine "
            "monatliche Entnahme. Der Rest und die Einmalzahlung gehen in "
            "dein übriges Vermögen. "
            "Nicht enthalten: lebenslange Leibrente, vorzeitige Entnahme "
            "und Vererbung des Depots."
        ),
        # Inheritance relationship options
        "inheritance.rel.ehegatte": ("Ehegatte / Lebenspartner (I, 500 K€)"),
        "inheritance.rel.kind": "Kind / Stiefkind (I, 400 K€)",
        "inheritance.rel.enkel": "Enkel (I, 200 K€)",
        "inheritance.rel.elternteil": "Elternteil (I, 100 K€)",
        "inheritance.rel.klasse_ii": (
            "Geschwister / Nichte / Neffe (II, 20 K€)"
        ),
        "inheritance.rel.klasse_iii": "Sonstige (III, 20 K€)",
        # Profile card
        "profile.section": "Profil",
        "profile.current_age_years": "Aktuelles Alter (Jahre)",
        "profile.current_age_months": "Aktuelles Alter (Monate)",
        "profile.retirement_age": "Renteneintrittsalter",
        "profile.end_age": "Endalter",
        "profile.currency": "Währung",
        "profile.inflation": "Durchschnittliche Inflationsrate (%)",
        "profile.debt_interest": "Sollzinssatz (%)",
        "profile.monthly_withdrawal": "Monatliche Entnahme (netto)",
        "profile.filing_status": "Einkommensteuer",
        "profile.filing_status_single": "Einzeln",
        "profile.filing_status_married": "Verheiratet, Zusammenveranlagung",
        "profile.partner_income": "Partner: zu versteuern im Jahr",
        "profile.has_children": "Ich habe Kinder (auch erwachsene)",
        # State pension card
        "pension.section": "Gesetzliche Rente",
        "pension.annual_income": "Jahreseinkommen",
        "pension.salary_growth": (
            "Durchschnittliche jährliche Gehaltssteigerung (%)"
        ),
        "pension.now_monthly": "Gesetzliche Rente heute (monatlich)",
        "pension.start_age": "Rentenbeginn-Alter (gesetzlich)",
        "pension.adjustment_rate": "Rentenanpassung p.a. (%)",
        "pension.no_penalty": ("Kein Abschlag bei vorzeitigem Renteneintritt"),
        "pension.penalty": (
            "Geschätzter Abschlag bei vorzeitigem Renteneintritt: "
            "-{amount} mtl. ({pct} Reduzierung)"
        ),
        "pension.achieved": (
            "Rente mit {age}: {amount} mtl. brutto "
            "({years} verbleibende(s) Arbeitsjahr(e), "
            "Renteneintritt mit {ret})"
        ),
        "common.pm_suffix": " mtl.",
        # Assets card
        "assets.section": "Vermögenswerte",
        "assets.defaults_note": (
            "Standardwerte: ETF 6,0 % | bAV 2,0 % | Cash 0,5 % (jährlich)"
        ),
        "asset.include": "In Prognose einbeziehen",
        "asset.delete": "Vermögenswert löschen",
        "assets.add": "Vermögenswert hinzufügen",
        "assets.reset": "Zurücksetzen",
        # Forecast outputs
        "forecast.chart": "Prognosediagramm",
        "forecast.table": "Jahrestabelle",
        "forecast.none": "Noch keine Prognose.",
        "forecast.total": "Gesamt mit {age}: {amount}",
        "forecast.total_todays_money": (
            "Gesamt mit {age} in heutigem Geld: {amount}"
        ),
        "forecast.total_scenario": " (Szenario: {scenario})",
        "chart.scenario": "{value} (Szenario: {scenario})",
        # Wer den Lebensunterhalt bezahlt, und die Probe eines Jahres
        "cashflow.title": "Wer bezahlt meinen Lebensunterhalt?",
        "cashflow.help": (
            "Ein Balken je Lebensjahr in der Rente, als Monatsdurchschnitt. "
            "Die durchgezogene Linie ist dein Bedarf: deine Netto-Entnahme "
            "mit Inflation plus Einkommensteuer, Versicherung und die Steuer "
            "auf den ETF-Verkauf, der das bezahlt. Die "
            "gestrichelte Linie ist nur die Netto-Entnahme. Zuerst zählen "
            "Einkünfte, vor Steuern: gesetzliche Rente, VBLklassik, "
            "monatliche bAV-Auszahlung, Teilzeiteinkommen und Monatsrate des "
            "Altersvorsorgedepots. Den Rest zahlt dein Vermögen, "
            "erst Cash, dann ETF, und was es nicht zahlen kann, wird "
            "geliehen. Eine Erbschaft oder eine "
            "einmalige Auszahlung steht nicht in den Balken: Sie tilgt "
            "Schulden und wird dann angelegt. Nur ohne ETF und Cash "
            "bezahlt sie einen Monat mit. Der ETF-Teil eines Balkens ist der "
            "ganze verkaufte Betrag samt Steuer. Die Steuer auf die Zinsen "
            "deines Cash wird von den Zinsen einbehalten und steht nicht in "
            "den Balken. Nicht benötigte Einkünfte "
            "stehen nicht in den Balken: Sie tilgen Schulden oder werden "
            "angelegt. Das Diagramm nutzt deine eingegebenen Werte, nicht "
            "das Szenario. Klicke auf einen Balken oder wähle ein Jahr, um "
            "seine Zahlen zu sehen."
        ),
        "cashflow.todays_money": "In heutigem Geld",
        "cashflow.no_retirement": (
            "Nichts anzuzeigen: Der Plan hat keinen Monat in der Rente."
        ),
        "cashflow.no_target": (
            "Nichts anzuzeigen: Die monatliche Entnahme ist 0, und sonst "
            "ist nichts zu zahlen."
        ),
        "cashflow.year": "Jahr im Detail",
        "cashflow.year_note": (
            "Klicke oben auf einen Balken oder wähle ein Jahr."
        ),
        "cashflow.age": "Alter {age}",
        "cashflow.age_month": "Alter {age} ({months} Monat)",
        "cashflow.age_months": "Alter {age} ({months} Monate)",
        "cashflow.target": "Netto-Entnahme",
        "cashflow.income_tax": "Einkommensteuer",
        "cashflow.social_insurance": (
            "Kranken-, Pflege- und Sozialversicherung"
        ),
        "cashflow.total_need": "Bedarf insgesamt",
        "cashflow.state_pension": "Gesetzliche Rente",
        "cashflow.vbl_pension": "VBLklassik",
        "cashflow.bav_payout": "bAV-Auszahlung",
        "cashflow.part_time_income": "Teilzeiteinkommen",
        "cashflow.inheritance": "Erbschaft",
        "cashflow.depot_payout": "Altersvorsorgedepot",
        "cashflow.from_etf": "ETF",
        "cashflow.from_cash": "Cash",
        "cashflow.borrowed": "Geliehen",
        "cashflow.from_assets": "Aus dem Vermögen",
        "cashflow.breakdown": "Lebensunterhalt pro Monat",
        "cashflow.breakdown_nominal": (
            "Monatsdurchschnitt, im Geld dieses Jahres. Einkünfte vor Steuern."
        ),
        "cashflow.breakdown_real": (
            "Monatsdurchschnitt, in heutigem Geld. Einkünfte vor Steuern."
        ),
        "cashflow.not_retired": "Keine Entnahme vor der Rente.",
        "cashflow.extras": "In denselben Monaten",
        "cashflow.tax_rate": "Einkommensteuer in % der Bruttoeinkünfte",
        "cashflow.sale_tax": "Steuer auf den ETF-Verkauf",
        "cashflow.surplus_invested": "Überschüssige Einkünfte, angelegt",
        "cashflow.surplus_repaid": (
            "Überschüssige Einkünfte, zur Tilgung von Schulden"
        ),
        "cashflow.uninvested_income": (
            "Überschüssige Einkünfte, nicht angelegt"
        ),
        "cashflow.interest_tax": (
            "Bereits von deinen Cash-Zinsen abgezogen (Steuer)"
        ),
        "cashflow.one_time": "Einmalzahlungen dieses Jahres",
        "cashflow.one_time_note": (
            "Volle Beträge im Geld dieses Jahres, keine Monatsdurchschnitte. "
            "Der Steuersatz des Jahres zählt nur die laufenden Einkünfte."
        ),
        "cashflow.one_time_gross": "Betrag vor Steuern",
        "cashflow.one_time_tax": "Steuer",
        "cashflow.one_time_net": "Betrag nach Steuern",
        "cashflow.one_time_repaid": "Zur Tilgung von Schulden",
        "cashflow.one_time_to_etf": "In ETF angelegt",
        "cashflow.one_time_to_cash": "In Cash angelegt",
        "cashflow.one_time_living_costs": "Für den Lebensunterhalt",
        "cashflow.one_time_uninvested": "Nicht angelegt",
        "cashflow.one_time_tax_inheritance": (
            "Die Steuer ist die Erbschaftsteuer."
        ),
        "cashflow.one_time_tax_payout": (
            "Die Steuer ist die zusätzliche Einkommensteuer dieses Jahres "
            "durch diese Zahlung."
        ),
        "cashflow.one_time_note_bav_payout": (
            "Fallen Beiträge zur Kranken- und Pflegeversicherung an, folgen "
            "sie zehn Jahre lang jeden Monat."
        ),
        "cashflow.one_time_note_depot_payout": (
            "In der Krankenversicherung der Rentner ist diese Zahlung "
            "beitragsfrei. Freiwillig Versicherte zahlen darauf "
            "zehn Jahre lang jeden Monat Beiträge."
        ),
        "cashflow.reconciliation": (
            "Veränderung des Gesamtwerts in diesem Jahr"
        ),
        "cashflow.reconciliation_note": (
            "Ganzes Jahr, immer im Geld dieses Jahres."
        ),
        "cashflow.opening": "Gesamt mit {years} Jahren, {months} Monaten",
        "cashflow.closing": "Gesamt mit {years} Jahren, {months} Monaten",
        "cashflow.change_contributions": "Einzahlungen",
        "cashflow.change_income_received": "Einkünfte vor Steuern",
        "cashflow.change_depot_subsidy": "Staatliche Förderung",
        "cashflow.change_growth": "Wertzuwachs",
        "cashflow.change_target": "Netto-Entnahme",
        "cashflow.change_income_tax": "Einkommensteuer",
        "cashflow.change_one_time_tax": "Einkommensteuer auf Einmalzahlungen",
        "cashflow.change_social_insurance": (
            "Kranken-, Pflege- und Sozialversicherung"
        ),
        "cashflow.change_uninvested_income": (
            "Überschüssige Einkünfte, nicht angelegt"
        ),
        "cashflow.change_purchases": "Anschaffungen (voller Preis)",
        "cashflow.change_taxes_on_sales": "Steuer auf ETF-Verkäufe",
        "cashflow.change_interest_tax": "Steuer auf Cash-Zinsen",
        "cashflow.change_loan_interest": "Kreditzinsen",
        "cashflow.change_debt_interest": "Schuldzinsen",
        "cashflow.change_debt_written_off": "Erlassene Schulden (Insolvenz)",
        "cashflow.check_ok": "Probe stimmt. Differenz: {difference}",
        "cashflow.check_failed": (
            "Probe stimmt nicht. Ungeklärte Differenz: {difference}"
        ),
        # Retirement age and withdrawal above the chart
        "retire.title": "Wann kann ich in Rente gehen?",
        "retire.age": "Frühestes Renteneintrittsalter",
        "retire.withdrawal": "Höchste monatliche Entnahme (netto)",
        "retire.withdrawal_at": (
            "Höchste monatliche Entnahme (netto) bei Rente mit {age}"
        ),
        "retire.pending": "Wird berechnet ...",
        "retire.unavailable": "Mit diesen Eingaben nicht verfügbar",
        "retire.no_age": "kein Alter bis {end}",
        "retire.now": "{age} (ab sofort)",
        "retire.no_withdrawal": "weniger als {amount}",
        "retire.no_limit": "{amount} oder mehr",
        "retire.scenario": "/ {value}",
        "retire.scenario_difference": "/ {value} ({difference})",
        "retire.scenario_label": "Szenario:",
        "retire.scenario_note": (
            "Blass: das Szenario der Schieberegler. Erster Wert: deine "
            "Eingaben."
        ),
        "retire.fails_again": (
            "Später ist nicht immer besser: Mit {age} müsstest du dir Geld "
            "leihen."
        ),
        "retire.help": (
            "Eine Regel für beide Antworten: Bis zum Endalter leihst du dir "
            "nie Geld für Lebensunterhalt, Steuern und Versicherung. Die "
            "Entnahme ist, was dir danach bleibt. Dein Erspartes kann dann "
            "aufgebraucht sein. Die erste Antwort nutzt deine Entnahme, die "
            "zweite dein Renteneintrittsalter, in heutigem Geld und auf 10 "
            "abgerundet. Eingezahlt wird bis zum geprüften Alter, in eine "
            "bAV höchstens bis zur Auszahlung. Alles andere bleibt gleich, "
            "auch das Startalter von Renten. Schulden aus einer Anschaffung "
            "zählen nur, wenn zu wenig zum Leben bleibt. Der Pufferbetrag "
            "eines Notgroschens bleibt unberührt. Kein Versprechen: Renditen "
            "schwanken, und frühe Verluste schaden am meisten. Nach dem "
            "Schrägstrich steht das Szenario der Schieberegler."
        ),
        # Forecast table columns
        "table.year": "Jahr",
        "table.age": "Alter",
        "table.net_cashflow": "Netto-Cashflow p. a.",
        "table.taxes": "Steuern p. a.",
        "table.social_insurance": "Sozialabgaben p. a.",
        "table.depot_subsidy": "Förderung p. a.",
        # Notifications
        "notify.clear_cache_fail": (
            "Zwischenspeicher konnte nicht geleert werden: {error}"
        ),
        "notify.save_profile_fail": (
            "Profil konnte nicht gespeichert werden: {error}"
        ),
        "notify.save_profile_ok": "Profil „{name}“ gespeichert.",
        "notify.select_to_load": "Wähle ein Profil zum Laden aus.",
        "notify.load_profile_fail": (
            "Profil „{name}“ konnte nicht geladen werden: {error}"
        ),
        "notify.load_profile_ok": "Profil „{name}“ geladen.",
        "notify.select_to_delete": "Wähle ein Profil zum Löschen aus.",
        "notify.delete_profile_fail": (
            "Profil „{name}“ konnte nicht gelöscht werden: {error}"
        ),
        "notify.delete_profile_ok": "Profil „{name}“ gelöscht.",
        "notify.load_cache_fail": (
            "Die automatisch gespeicherten Eingaben konnten nicht geladen "
            "werden: {error}. Die App verwendet die Standardwerte."
        ),
        "notify.cache_kept": (
            "Die beschädigte Datei wurde als {path} aufbewahrt."
        ),
        "notify.cache_not_kept": (
            "Eine Kopie der beschädigten Datei konnte nicht aufbewahrt "
            "werden: {error}."
        ),
        "notify.cache_unreadable": (
            "Die automatisch gespeicherten Eingaben konnten nicht gelesen "
            "werden: {error}. Die App verwendet die Standardwerte."
        ),
        "notify.autosave_off": (
            "Das automatische Speichern ist auf dieser Seite aus, damit deine "
            "Datei nicht verändert wird. Behebe das Problem und lade die "
            "Seite neu."
        ),
        "notify.uninvested_income": (
            "Ab {age} Jahren hast du mehr Einkünfte, als du brauchst, aber "
            "keinen Vermögenswert, der sie aufnimmt. Sie fehlen deshalb in "
            "der Prognose. Bitte lege einen ETF oder Cash an. Ein "
            "Notgroschen zählt nicht."
        ),
        "notify.values_too_large": (
            "Die Prognose kann nicht berechnet werden: Ein Alter, Betrag oder "
            "Zinssatz ist zu groß."
        ),
        "notify.save_cache_fail": (
            "Zwischenspeicher konnte nicht gespeichert werden: {error}"
        ),
        "notify.language_persist_fail": (
            "Spracheinstellung konnte nicht gespeichert werden: {error}"
        ),
        "notify.color_scheme_persist_fail": (
            "Farbschema-Einstellung konnte nicht gespeichert werden: {error}"
        ),
        # Panel-Hilfe (ein ?-Symbol je Eingabe-Panel statt Tooltips pro Feld)
        "panel.profile.help": (
            "Deine persönlichen und wirtschaftlichen Annahmen: heutiges "
            "Alter, Alter bei Renteneintritt und Alter, bis zu dem die "
            "Prognose läuft, die Anzeigewährung, die erwartete "
            "durchschnittliche Inflation, der Sollzins bei negativem "
            "Vermögen sowie der Betrag, der dir im Ruhestand jeden Monat "
            "bleiben soll, nach Einkommensteuer, Kranken- und "
            "Pflegeversicherung. Diese Abgaben berechnet die App aus deinen "
            "Einkünften jedes Jahres und rechnet sie dazu. Sie nimmt eine "
            "gesetzliche Versicherung an, auch vor dem Beginn der "
            "gesetzlichen Rente. Verheiratete werden zusammen veranlagt: "
            "Gib das zu versteuernde Einkommen deines Partners oder deiner "
            "Partnerin in heutigem Geld ein. Es zählt nur die Steuer, die "
            "durch deine eigenen Einkünfte dazukommt. Der Schieberegler "
            "neben der Inflation legt die Inflation des Szenarios im "
            "Diagramm fest: Inflation * (1 + Regler)."
        ),
        "panel.chart.help": (
            "Die Linien rechnen mit deinen eingegebenen Werten. Jeder Satz "
            "hat einen Schieberegler von -1 bis +1, der seinen Wert im "
            "Szenario festlegt: Satz * (1 + Regler), also ergeben 6% mit 0,5 "
            "dann 9%. Der schattierte Bereich liegt zwischen deinem "
            "Gesamtvermögen und dem des Szenarios, mit allen Reglern "
            "zugleich und über die ganze Zeit. Er erscheint, sobald ein "
            "Regler einen Satz ändert. Das Szenario sagt nichts darüber, wie "
            "wahrscheinlich ein Ergebnis ist. In heutigem Geld teilt die "
            "Linien durch den Preisanstieg seit heute mit deiner Inflation "
            "und das Szenario durch den mit seiner eigenen Inflation."
        ),
        "panel.pension.help": (
            "Eingaben zur gesetzlichen Rente (DRV): aktuelles "
            "Bruttojahresgehalt und die bereits erworbene Monatsrente in "
            "heutigem Geld sowie das Alter des Rentenbeginns. Durch die "
            "durchschnittliche jährliche Gehaltssteigerung bringen spätere "
            "Arbeitsjahre mehr Rente als frühere. Die Rentenanpassung p.a. "
            "lässt die Rente über die Zeit unabhängig von der "
            "Preisinflation wachsen; liegt sie unter deiner Inflationsrate, "
            "verliert die Rente real an Wert. Ihr Schieberegler legt die "
            "Anpassung des Szenarios im Diagramm fest. Die "
            "schreibgeschützten Zeilen zeigen den jährlichen Rentenzuwachs, "
            "einen etwaigen Abschlag bei frühem Beginn und die sich daraus "
            "ergebende erreichte Monatsrente vor Steuern und Versicherung."
        ),
        "panel.assets.help": (
            "Deine Vermögensbausteine. Füge ETF, bAV, Cash, Erbschaft, "
            "VBLklassik, Anschaffungen, ein Altersvorsorgedepot oder ein "
            "Teilzeiteinkommen hinzu; jeder Typ zeigt nur die relevanten "
            "Felder. Eine Anschaffung ist ein geplanter Kauf in einem "
            "bestimmten Alter, auf einmal bezahlt oder über einen Kredit "
            "finanziert, den du monatlich tilgst; sie wird aus deinem "
            "Vermögen bezahlt, das Gekaufte zählt nicht als Vermögen. Ein "
            "Teilzeiteinkommen gibst du brutto und in heutigem Geld ein, es "
            "steigt mit der Inflation. Es wird bis zum Monat vor dem "
            "Endalter gezahlt. Im Ruhestand deckt es zuerst deine "
            "Lebenshaltungskosten, der Rest wird angelegt. Mit dem "
            "Augen-Symbol kannst du einen Vermögenswert für "
            "Was-wäre-wenn-Szenarien ein- oder ausblenden. Die jährliche "
            "Beitragsanpassung verändert den monatlichen Beitrag einmal pro "
            "Prognosejahr (z. B. als Inflationsausgleich); sie darf negativ "
            "sein, der Beitrag wird jedoch nie kleiner als null. Der "
            "Schieberegler neben der jährlichen Rendite legt die Rendite "
            "des Szenarios im Diagramm fest. Gib Renditen vor Steuern ein: "
            "Zinsen auf Cash werden sofort versteuert, Gewinne eines ETF "
            "beim Verkauf. Beide teilen sich den Sparerpauschbetrag von "
            "1.000 EUR im Jahr. Ein als Notgroschen markiertes "
            "Cash-Konto schützt genau seinen Pufferbetrag: Was darüber "
            "liegt, wird wie anderes Cash ausgegeben, und bei 0 bleibt "
            "nichts erhalten. Alle Zahlungen nutzen zuerst Cash, dann deine "
            "ETFs. Im Ruhestand wird eine Lücke jeden Monat mit "
            "dem letzten monatlichen Beitrag aus den ETFs aufgefüllt. Du "
            "entscheidest, ob der Pufferbetrag fest bleibt oder ab heute "
            "jährlich um einen Prozentsatz steigt."
        ),
    },
}


def available_languages() -> list[str]:
    """Return the supported language codes, default first.

    Returns:
        The supported language codes (``["en", "de"]``).
    """
    codes = [DEFAULT_LANGUAGE]
    codes.extend(code for code in TRANSLATIONS if code != DEFAULT_LANGUAGE)
    return codes


def normalize_language(value: object) -> str:
    """Coerce an arbitrary value to a supported language code.

    Args:
        value: The candidate language code (e.g. from cached state or a widget).

    Returns:
        The matching supported code, or :data:`DEFAULT_LANGUAGE` if the value is
        not a recognised language.
    """
    if isinstance(value, str):
        candidate = value.strip().lower()
        if candidate in TRANSLATIONS:
            return candidate
    return DEFAULT_LANGUAGE


def translate(key: str, language: str) -> str:
    """Look up a user-facing string by key for the given language.

    Falls back to English when the key is missing from the requested language,
    and to the raw key when it is missing from English too, so a missing
    translation degrades gracefully rather than raising.

    Args:
        key: The catalog key (e.g. ``"nav.file"``).
        language: The requested language code; unknown codes resolve to
            :data:`DEFAULT_LANGUAGE`.

    Returns:
        The translated string, or the English fallback, or the key itself.
    """
    lang = normalize_language(language)
    table = TRANSLATIONS.get(lang, TRANSLATIONS[DEFAULT_LANGUAGE])
    if key in table:
        return table[key]
    return TRANSLATIONS[DEFAULT_LANGUAGE].get(key, key)


def make_translator(language: str) -> Callable[[str], str]:
    """Build a translator bound to a single language.

    Args:
        language: The language code to bind.

    Returns:
        A callable that maps a catalog key to its translated string via
        :func:`translate`.
    """
    lang = normalize_language(language)
    return lambda key: translate(key, lang)
