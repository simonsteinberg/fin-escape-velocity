"""Load and validate configuration values used by forecasts."""

from __future__ import annotations

import json
import math
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

from finev.models import InheritanceRelationship

CONFIG_PATH = Path(__file__).with_name("config.json")
MAX_EARLY_RETIREMENT_YEARS = 4

# Ordered taxable-amount thresholds for the Erbschaftsteuer brackets.
_ERBSCHAFTSTEUER_THRESHOLDS = [
    75_000.0,
    300_000.0,
    600_000.0,
    6_000_000.0,
    13_000_000.0,
    26_000_000.0,
]


@dataclass(frozen=True)
class DrvConfig:
    """Configuration for state pension (DRV) calculations."""

    rentenabschlag_pro_jahr: float
    rente_pro_rentenpunkt_euro: float
    durchschnitts_jahresentgelt_euro: float
    maximale_rentenpunkte_pro_jahr: float
    brutto_rente_steuersatz: float


@dataclass(frozen=True)
class VblConfig:
    """Configuration for VBLklassik occupational pension calculations.

    Attributes:
        rente_pro_punkt_euro: Gross monthly pension per Versorgungspunkt, for
            life (the VBL point value, e.g. ``4.0`` €/point).
        brutto_rente_steuersatz: Default flat tax rate applied to the gross VBL
            pension. Used when an asset does not override it. By law only the
            part from untaxed contributions is taxed in full, see
            ``docs/specs/income-tax.md``.
    """

    rente_pro_punkt_euro: float
    brutto_rente_steuersatz: float


@dataclass(frozen=True)
class AvdConfig:
    """Statutory parameters of the Altersvorsorgedepot (from 2027).

    The sources (with verbatim excerpts) are collected in
    ``docs/sources/altersvorsorgedepot.md``. The two tax rates at the end are
    planning assumptions, not statutory figures.

    Attributes:
        grundzulage_stufe_1_satz: Allowance rate on the first tier of own
            contributions (§ 84 EStG).
        grundzulage_stufe_1_bis_euro: Upper end of the first tier per year.
        grundzulage_stufe_2_satz: Allowance rate on the second tier, which
            ends at ``gefoerderter_hoechstbeitrag_euro``.
        gefoerderter_hoechstbeitrag_euro: Own contributions per year that are
            subsidised at most (§§ 10a, 84 EStG).
        kinderzulage_satz: Child allowance per euro of own contribution and
            child (§ 85 EStG).
        kinderzulage_max_euro: Maximum child allowance per child and year.
        berufseinsteigerbonus_euro: One-time bonus for young savers (§ 84).
        berufseinsteigerbonus_unter_alter: The bonus requires an age below
            this at the start of the contribution year.
        mindesteigenbeitrag_euro: Own contribution per year below which no
            allowance is granted at all (§ 86 EStG).
        hoechsteinzahlung_euro: Own contributions a contract may accept per
            year (§ 1 Abs. 1 Nr. 5 AltZertG).
        auszahlungsbeginn_min_alter: Earliest payout start age.
        auszahlungsbeginn_max_alter: Latest payout start age.
        auszahlungsplan_ende_min_alter: Earliest end age of a payout plan.
        teilkapitalauszahlung_max_anteil: Largest share of the capital that
            may be paid out at once at the payout start.
        ungefoerdert_steuerpflichtiger_ertragsanteil: Taxable share of the
            gains on unsubsidised contributions once the contract has run for
            ``ungefoerdert_mindestlaufzeit_jahre`` (§ 22 Nr. 5 Satz 2 c with
            § 20 Abs. 1 Nr. 6 Satz 2 EStG).
        ungefoerdert_mindestlaufzeit_jahre: Contract years needed for that
            reduced taxable share.
        auszahlung_steuersatz: Default flat tax rate on monthly payouts.
        teilkapitalauszahlung_steuersatz: Default flat tax rate on the
            one-time payment.
    """

    grundzulage_stufe_1_satz: float
    grundzulage_stufe_1_bis_euro: float
    grundzulage_stufe_2_satz: float
    gefoerderter_hoechstbeitrag_euro: float
    kinderzulage_satz: float
    kinderzulage_max_euro: float
    berufseinsteigerbonus_euro: float
    berufseinsteigerbonus_unter_alter: int
    mindesteigenbeitrag_euro: float
    hoechsteinzahlung_euro: float
    auszahlungsbeginn_min_alter: int
    auszahlungsbeginn_max_alter: int
    auszahlungsplan_ende_min_alter: int
    teilkapitalauszahlung_max_anteil: float
    ungefoerdert_steuerpflichtiger_ertragsanteil: float
    ungefoerdert_mindestlaufzeit_jahre: int
    auszahlung_steuersatz: float
    teilkapitalauszahlung_steuersatz: float


@dataclass(frozen=True)
class EtfTaxConfig:
    """Configuration for ETF taxation."""

    abgeltungssteuer: float
    solidaritaetszuschlag: float
    kirchensteuer: float
    steuerfreibetrag_euro: float
    teilfreistellung: float

    @property
    def effective_tax_rate(self) -> float:
        """Return the effective tax rate on taxable ETF gains."""
        return self.abgeltungssteuer * (
            1 + self.solidaritaetszuschlag + self.kirchensteuer
        )

    @property
    def taxable_share(self) -> float:
        """Return the share of ETF gains that is taxable."""
        return 1 - self.teilfreistellung


@dataclass(frozen=True)
class StepTable:
    """A table from the law whose rows hold from a whole number upwards.

    Attributes:
        starts: First year or age of each row, ascending.
        values: Value of each row.
    """

    starts: tuple[int, ...]
    values: tuple[float, ...]

    def at(self, key: int) -> float:
        """Return the value of the row that *key* falls into.

        Args:
            key: Year or age to look up. A key below the first row gets the
                value of the first row.

        Returns:
            The value of the last row that starts at or before *key*.
        """
        return self.values[max(bisect_right(self.starts, key) - 1, 0)]


@dataclass(frozen=True)
class EstConfig:
    """Income tax parameters (EStG and SolzG) for one person and year.

    The sources are collected in ``docs/sources/income-tax.md``. The rates of
    the solidarity surcharge and the church tax are in :class:`EtfTaxConfig`.

    Attributes:
        grundfreibetrag_euro: Income up to this is free of tax.
        zone_2_bis_euro: Upper end of the first progression zone.
        zone_3_bis_euro: Upper end of the second progression zone.
        zone_4_bis_euro: Upper end of the zone taxed at ``zone_4_satz``.
        zone_2_quadratisch: Quadratic coefficient of the first zone, per 10,000
            euros.
        zone_2_linear: Linear coefficient of the first zone, per 10,000 euros.
        zone_3_quadratisch: Quadratic coefficient of the second zone.
        zone_3_linear: Linear coefficient of the second zone.
        zone_3_sockel_euro: Tax at the start of the second zone.
        zone_4_satz: Marginal rate of the fourth zone.
        zone_4_abzug_euro: Amount subtracted in the fourth zone.
        zone_5_satz: Top marginal rate.
        zone_5_abzug_euro: Amount subtracted in the top zone.
        soli_freigrenze_euro: Income tax up to which no solidarity surcharge is
            due (§ 3 Abs. 3 SolzG), for a single person.
        soli_milderungssatz: Cap on the surcharge as a share of the income tax
            above that limit (§ 4 SolzG).
        arbeitnehmer_pauschbetrag_euro: Allowance on wages (§ 9a EStG).
        renten_pauschbetrag_euro: Allowance on pensions and payouts taxed under
            § 22 Nr. 1 and 5 EStG together (§ 9a EStG).
        sonderausgaben_pauschbetrag_euro: Lump sum for special expenses (§
            10c).
        sonstige_vorsorge_hoechstbetrag_euro: Cap under which unemployment
            insurance is deductible next to health and care insurance (§ 10
            Abs. 4).
        krankengeld_kuerzung: Share of the health contribution that is not
            deductible when it gives a claim to sick pay (§ 10 Abs. 1 Nr. 3).
        besteuerungsanteil_ab_rentenbeginn_jahr: Taxable share of a state
            pension by the year it starts (§ 22 Nr. 1 EStG).
        ertragsanteil_ab_rentenbeginn_alter: Taxable share of a pension from
            taxed contributions by the age at its start (§ 22 Nr. 1 EStG).
        altersentlastung_satz_ab_jahr: Relief for people above 64 as a share of
            wages and fully taxed payouts, by the calendar year after the 64th
            birthday (§ 24a EStG).
        altersentlastung_hoechstbetrag_euro_ab_jahr: Highest relief per person
            and year, by the same calendar year.
    """

    grundfreibetrag_euro: float
    zone_2_bis_euro: float
    zone_3_bis_euro: float
    zone_4_bis_euro: float
    zone_2_quadratisch: float
    zone_2_linear: float
    zone_3_quadratisch: float
    zone_3_linear: float
    zone_3_sockel_euro: float
    zone_4_satz: float
    zone_4_abzug_euro: float
    zone_5_satz: float
    zone_5_abzug_euro: float
    soli_freigrenze_euro: float
    soli_milderungssatz: float
    arbeitnehmer_pauschbetrag_euro: float
    renten_pauschbetrag_euro: float
    sonderausgaben_pauschbetrag_euro: float
    sonstige_vorsorge_hoechstbetrag_euro: float
    krankengeld_kuerzung: float
    besteuerungsanteil_ab_rentenbeginn_jahr: StepTable
    ertragsanteil_ab_rentenbeginn_alter: StepTable
    altersentlastung_satz_ab_jahr: StepTable
    altersentlastung_hoechstbetrag_euro_ab_jahr: StepTable


@dataclass(frozen=True)
class SvConfig:
    """Social insurance parameters (SGB III, IV, V, VI and XI).

    Rates are shares of the contribution base, amounts are euros per month. The
    sources are collected in ``docs/sources/income-tax.md``.

    Attributes:
        rente_beitragssatz: Pension insurance, both halves together.
        arbeitslosen_beitragssatz: Unemployment insurance, both halves
            together.
        kranken_beitragssatz: General health insurance rate, both halves
            together.
        kranken_beitragssatz_ermaessigt: Reduced health insurance rate for
            members without a claim to sick pay, both halves together.
        kranken_zusatzbeitragssatz: Average additional health insurance rate.
        pflege_beitragssatz: Care insurance, without the childless surcharge.
        pflege_kinderlosenzuschlag: Surcharge for childless members.
        bemessungsgrenze_rente_monat_euro: Monthly ceiling of pension and
            unemployment insurance.
        bemessungsgrenze_kranken_monat_euro: Monthly ceiling of health and care
            insurance.
        minijob_grenze_monat_euro: Highest monthly wage of a mini-job.
        minijob_rente_arbeitgebersatz: Employer's pension rate in a mini-job.
        minijob_rente_mindestbasis_monat_euro: Lowest monthly base for the
            pension contribution of a mini-job.
        uebergangsbereich_bis_monat_euro: Upper end of the transition range.
        uebergangsbereich_faktor: Factor F of § 20 Abs. 2a SGB IV.
        versorgungsbezuege_freibetrag_monat_euro: Occupational pensions up to
            this are free of contributions; above it, it is an allowance for
            health insurance only (§ 226 Abs. 2 SGB V, § 57 Abs. 1 SGB XI).
    """

    rente_beitragssatz: float
    arbeitslosen_beitragssatz: float
    kranken_beitragssatz: float
    kranken_beitragssatz_ermaessigt: float
    kranken_zusatzbeitragssatz: float
    pflege_beitragssatz: float
    pflege_kinderlosenzuschlag: float
    bemessungsgrenze_rente_monat_euro: float
    bemessungsgrenze_kranken_monat_euro: float
    minijob_grenze_monat_euro: float
    minijob_rente_arbeitgebersatz: float
    minijob_rente_mindestbasis_monat_euro: float
    uebergangsbereich_bis_monat_euro: float
    uebergangsbereich_faktor: float
    versorgungsbezuege_freibetrag_monat_euro: float


@dataclass(frozen=True)
class InsolvencyConfig:
    """Configuration for the Privatinsolvenz (personal insolvency) floor.

    Attributes:
        schwelle_euro: The most negative total wealth a forecast may reach. Once
            the debt would drive total wealth below ``-schwelle_euro`` it is
            capped here (Privatinsolvenz); the total stays at the floor unless a
            later inheritance repays the capped debt.
    """

    schwelle_euro: float


@dataclass(frozen=True)
class InheritanceTaxBrackets:
    """Flat tax rates for each Erbschaftsteuer bracket.

    German Erbschaftsteuer is not a marginal tax: the applicable rate is applied
    to the entire taxable amount (gross minus Freibetrag).  The bracket is
    determined by which range the taxable amount falls into.
    """

    bis_75k: float
    bis_300k: float
    bis_600k: float
    bis_6m: float
    bis_13m: float
    bis_26m: float
    ueber_26m: float

    def rate_for(self, taxable_amount: float) -> float:
        """Return the flat tax rate that applies to *taxable_amount*.

        Args:
            taxable_amount: Amount after subtracting the Freibetrag.

        Returns:
            Applicable flat rate as a decimal fraction.
        """
        rates = [
            self.bis_75k,
            self.bis_300k,
            self.bis_600k,
            self.bis_6m,
            self.bis_13m,
            self.bis_26m,
            self.ueber_26m,
        ]
        # There are 7 rates but only 6 thresholds: the final rate applies to any
        # amount above the last threshold, so the lengths differ by design.
        for threshold, rate in zip(
            _ERBSCHAFTSTEUER_THRESHOLDS, rates, strict=False
        ):
            if taxable_amount <= threshold:
                return rate
        return rates[-1]


@dataclass(frozen=True)
class InheritanceTaxRelationship:
    """Freibetrag and tax brackets for a specific heir relationship.

    Attributes:
        freibetrag_euro: Tax-free allowance in euros.
        brackets: Applicable tax rates per bracket.
    """

    freibetrag_euro: float
    brackets: InheritanceTaxBrackets


@dataclass(frozen=True)
class InheritanceTaxConfig:
    """Inheritance tax configuration for all heir relationship types.

    Attributes:
        ehegatte: Ehegatten / eingetragene Lebenspartner (Klasse I, 500 000 €).
        kind: Kinder und Stiefkinder (Klasse I, 400 000 €).
        enkel: Enkel (Klasse I, 200 000 €).
        elternteil: Eltern (Klasse I, 100 000 €).
        klasse_ii: Geschwister, Nichten, Neffen etc. (Klasse II, 20 000 €).
        klasse_iii: Alle übrigen Erben (Klasse III, 20 000 €).
    """

    ehegatte: InheritanceTaxRelationship
    kind: InheritanceTaxRelationship
    enkel: InheritanceTaxRelationship
    elternteil: InheritanceTaxRelationship
    klasse_ii: InheritanceTaxRelationship
    klasse_iii: InheritanceTaxRelationship

    def compute_tax(
        self,
        gross_amount: float,
        relationship: InheritanceRelationship,
    ) -> float:
        """Return the Erbschaftsteuer for a given gross inheritance.

        Args:
            gross_amount: Total inherited amount before tax.
            relationship: Heir relationship determining Freibetrag and brackets.

        Returns:
            Tax amount in the same currency as *gross_amount*.

        Raises:
            KeyError: If *relationship* is not a recognised relationship.
        """
        rel_map: dict[InheritanceRelationship, InheritanceTaxRelationship] = {
            InheritanceRelationship.EHEGATTE: self.ehegatte,
            InheritanceRelationship.KIND: self.kind,
            InheritanceRelationship.ENKEL: self.enkel,
            InheritanceRelationship.ELTERNTEIL: self.elternteil,
            InheritanceRelationship.KLASSE_II: self.klasse_ii,
            InheritanceRelationship.KLASSE_III: self.klasse_iii,
        }
        if relationship not in rel_map:
            raise KeyError(
                f"Unknown inheritance relationship: {relationship!r}"
            )
        rel = rel_map[relationship]
        taxable = max(gross_amount - rel.freibetrag_euro, 0.0)
        if taxable == 0.0:
            return 0.0
        return taxable * rel.brackets.rate_for(taxable)


@dataclass(frozen=True)
class BavConfig:
    """Tax rates on the payout of a bAV.

    Both are planning assumptions, not legal rates (``docs/specs/bav.md``).

    Attributes:
        auszahlung_steuersatz: Flat rate on the monthly payouts.
        einmalzahlung_steuersatz: Flat rate on a payout of the whole balance
            at once.
    """

    auszahlung_steuersatz: float
    einmalzahlung_steuersatz: float


@dataclass(frozen=True)
class FinevConfig:
    """Typed configuration values used across the forecast."""

    drv: DrvConfig
    vbl: VblConfig
    bav: BavConfig
    avd: AvdConfig
    etf: EtfTaxConfig
    inheritance_tax: InheritanceTaxConfig
    insolvency: InsolvencyConfig
    est: EstConfig
    sv: SvConfig

    @property
    def capital_gains_tax_rate(self) -> float:
        """Return the effective capital gains tax rate."""
        return self.etf.effective_tax_rate


def load_config(path: Path | None = None) -> FinevConfig:
    """Load and validate configuration from a JSON file."""
    config_path = path or CONFIG_PATH
    with config_path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)
    if not isinstance(raw, dict):
        raise ValueError("Config file must contain a JSON object.")
    config = _parse_config(raw)
    _validate_config(config)
    return config


@lru_cache(maxsize=1)
def get_config() -> FinevConfig:
    """Return the cached configuration values."""
    return load_config()


def _parse_brackets(
    raw: dict[str, Any], klasse: str
) -> InheritanceTaxBrackets:
    """Parse one Erbschaftsteuer bracket set for a given tax class.

    Args:
        raw: Decoded config JSON object.
        klasse: Tax-class token used in the config keys (``"I"``, ``"II"`` or
            ``"III"``), e.g. ``ERBSCHAFTSTEUER_KLASSE_<klasse>_BIS_75K``.

    Returns:
        Parsed bracket rates for the class.
    """
    prefix = f"ERBSCHAFTSTEUER_KLASSE_{klasse}"
    return InheritanceTaxBrackets(
        bis_75k=_require_float(raw, f"{prefix}_BIS_75K"),
        bis_300k=_require_float(raw, f"{prefix}_BIS_300K"),
        bis_600k=_require_float(raw, f"{prefix}_BIS_600K"),
        bis_6m=_require_float(raw, f"{prefix}_BIS_6M"),
        bis_13m=_require_float(raw, f"{prefix}_BIS_13M"),
        bis_26m=_require_float(raw, f"{prefix}_BIS_26M"),
        ueber_26m=_require_float(raw, f"{prefix}_UEBER_26M"),
    )


def _parse_avd(raw: dict[str, Any]) -> AvdConfig:
    """Parse the Altersvorsorgedepot parameters (``AVD_*`` keys)."""
    return AvdConfig(
        grundzulage_stufe_1_satz=_require_float(
            raw, "AVD_GRUNDZULAGE_STUFE_1_SATZ"
        ),
        grundzulage_stufe_1_bis_euro=_require_float(
            raw, "AVD_GRUNDZULAGE_STUFE_1_BIS_EURO"
        ),
        grundzulage_stufe_2_satz=_require_float(
            raw, "AVD_GRUNDZULAGE_STUFE_2_SATZ"
        ),
        gefoerderter_hoechstbeitrag_euro=_require_float(
            raw, "AVD_GEFOERDERTER_HOECHSTBEITRAG_EURO"
        ),
        kinderzulage_satz=_require_float(raw, "AVD_KINDERZULAGE_SATZ"),
        kinderzulage_max_euro=_require_float(raw, "AVD_KINDERZULAGE_MAX_EURO"),
        berufseinsteigerbonus_euro=_require_float(
            raw, "AVD_BERUFSEINSTEIGERBONUS_EURO"
        ),
        berufseinsteigerbonus_unter_alter=_require_int(
            raw, "AVD_BERUFSEINSTEIGERBONUS_UNTER_ALTER"
        ),
        mindesteigenbeitrag_euro=_require_float(
            raw, "AVD_MINDESTEIGENBEITRAG_EURO"
        ),
        hoechsteinzahlung_euro=_require_float(
            raw, "AVD_HOECHSTEINZAHLUNG_EURO"
        ),
        auszahlungsbeginn_min_alter=_require_int(
            raw, "AVD_AUSZAHLUNGSBEGINN_MIN_ALTER"
        ),
        auszahlungsbeginn_max_alter=_require_int(
            raw, "AVD_AUSZAHLUNGSBEGINN_MAX_ALTER"
        ),
        auszahlungsplan_ende_min_alter=_require_int(
            raw, "AVD_AUSZAHLUNGSPLAN_ENDE_MIN_ALTER"
        ),
        teilkapitalauszahlung_max_anteil=_require_float(
            raw, "AVD_TEILKAPITALAUSZAHLUNG_MAX_ANTEIL"
        ),
        ungefoerdert_steuerpflichtiger_ertragsanteil=_require_float(
            raw, "AVD_UNGEFOERDERT_STEUERPFLICHTIGER_ERTRAGSANTEIL"
        ),
        ungefoerdert_mindestlaufzeit_jahre=_require_int(
            raw, "AVD_UNGEFOERDERT_MINDESTLAUFZEIT_JAHRE"
        ),
        auszahlung_steuersatz=_require_float(raw, "AVD_AUSZAHLUNG_STEUERSATZ"),
        teilkapitalauszahlung_steuersatz=_require_float(
            raw, "AVD_TEILKAPITALAUSZAHLUNG_STEUERSATZ"
        ),
    )


def _parse_est(raw: dict[str, Any]) -> EstConfig:
    """Parse the income tax parameters (``EST_*`` keys)."""
    return EstConfig(
        grundfreibetrag_euro=_require_float(raw, "EST_GRUNDFREIBETRAG_EURO"),
        zone_2_bis_euro=_require_float(raw, "EST_ZONE_2_BIS_EURO"),
        zone_3_bis_euro=_require_float(raw, "EST_ZONE_3_BIS_EURO"),
        zone_4_bis_euro=_require_float(raw, "EST_ZONE_4_BIS_EURO"),
        zone_2_quadratisch=_require_float(raw, "EST_ZONE_2_QUADRATISCH"),
        zone_2_linear=_require_float(raw, "EST_ZONE_2_LINEAR"),
        zone_3_quadratisch=_require_float(raw, "EST_ZONE_3_QUADRATISCH"),
        zone_3_linear=_require_float(raw, "EST_ZONE_3_LINEAR"),
        zone_3_sockel_euro=_require_float(raw, "EST_ZONE_3_SOCKEL_EURO"),
        zone_4_satz=_require_float(raw, "EST_ZONE_4_SATZ"),
        zone_4_abzug_euro=_require_float(raw, "EST_ZONE_4_ABZUG_EURO"),
        zone_5_satz=_require_float(raw, "EST_ZONE_5_SATZ"),
        zone_5_abzug_euro=_require_float(raw, "EST_ZONE_5_ABZUG_EURO"),
        soli_freigrenze_euro=_require_float(raw, "EST_SOLI_FREIGRENZE_EURO"),
        soli_milderungssatz=_require_float(raw, "EST_SOLI_MILDERUNGSSATZ"),
        arbeitnehmer_pauschbetrag_euro=_require_float(
            raw, "EST_ARBEITNEHMER_PAUSCHBETRAG_EURO"
        ),
        renten_pauschbetrag_euro=_require_float(
            raw, "EST_RENTEN_PAUSCHBETRAG_EURO"
        ),
        sonderausgaben_pauschbetrag_euro=_require_float(
            raw, "EST_SONDERAUSGABEN_PAUSCHBETRAG_EURO"
        ),
        sonstige_vorsorge_hoechstbetrag_euro=_require_float(
            raw, "EST_SONSTIGE_VORSORGE_HOECHSTBETRAG_EURO"
        ),
        krankengeld_kuerzung=_require_float(raw, "EST_KRANKENGELD_KUERZUNG"),
        besteuerungsanteil_ab_rentenbeginn_jahr=_require_step_table(
            raw, "EST_BESTEUERUNGSANTEIL_AB_RENTENBEGINN_JAHR"
        ),
        ertragsanteil_ab_rentenbeginn_alter=_require_step_table(
            raw, "EST_ERTRAGSANTEIL_AB_RENTENBEGINN_ALTER"
        ),
        altersentlastung_satz_ab_jahr=_require_step_table(
            raw, "EST_ALTERSENTLASTUNG_SATZ_AB_JAHR"
        ),
        altersentlastung_hoechstbetrag_euro_ab_jahr=_require_step_table(
            raw,
            "EST_ALTERSENTLASTUNG_HOECHSTBETRAG_EURO_AB_JAHR",
            check=_require_non_negative,
        ),
    )


def _parse_sv(raw: dict[str, Any]) -> SvConfig:
    """Parse the social insurance parameters (``SV_*`` keys)."""
    return SvConfig(
        rente_beitragssatz=_require_float(raw, "SV_RENTE_BEITRAGSSATZ"),
        arbeitslosen_beitragssatz=_require_float(
            raw, "SV_ARBEITSLOSEN_BEITRAGSSATZ"
        ),
        kranken_beitragssatz=_require_float(raw, "SV_KRANKEN_BEITRAGSSATZ"),
        kranken_beitragssatz_ermaessigt=_require_float(
            raw, "SV_KRANKEN_BEITRAGSSATZ_ERMAESSIGT"
        ),
        kranken_zusatzbeitragssatz=_require_float(
            raw, "SV_KRANKEN_ZUSATZBEITRAGSSATZ"
        ),
        pflege_beitragssatz=_require_float(raw, "SV_PFLEGE_BEITRAGSSATZ"),
        pflege_kinderlosenzuschlag=_require_float(
            raw, "SV_PFLEGE_KINDERLOSENZUSCHLAG"
        ),
        bemessungsgrenze_rente_monat_euro=_require_float(
            raw, "SV_BEMESSUNGSGRENZE_RENTE_MONAT_EURO"
        ),
        bemessungsgrenze_kranken_monat_euro=_require_float(
            raw, "SV_BEMESSUNGSGRENZE_KRANKEN_MONAT_EURO"
        ),
        minijob_grenze_monat_euro=_require_float(
            raw, "SV_MINIJOB_GRENZE_MONAT_EURO"
        ),
        minijob_rente_arbeitgebersatz=_require_float(
            raw, "SV_MINIJOB_RENTE_ARBEITGEBERSATZ"
        ),
        minijob_rente_mindestbasis_monat_euro=_require_float(
            raw, "SV_MINIJOB_RENTE_MINDESTBASIS_MONAT_EURO"
        ),
        uebergangsbereich_bis_monat_euro=_require_float(
            raw, "SV_UEBERGANGSBEREICH_BIS_MONAT_EURO"
        ),
        uebergangsbereich_faktor=_require_float(
            raw, "SV_UEBERGANGSBEREICH_FAKTOR"
        ),
        versorgungsbezuege_freibetrag_monat_euro=_require_float(
            raw, "SV_VERSORGUNGSBEZUEGE_FREIBETRAG_MONAT_EURO"
        ),
    )


def _parse_config(raw: dict[str, Any]) -> FinevConfig:
    drv = DrvConfig(
        rentenabschlag_pro_jahr=_require_float(
            raw, "DRV_RENTENABSCHLAG_PRO_JAHR"
        ),
        rente_pro_rentenpunkt_euro=_require_float(
            raw, "DRV_RENTE_PRO_RENTENPUNKT_EURO"
        ),
        durchschnitts_jahresentgelt_euro=_require_float(
            raw, "DRV_DURCHSCHNITTS_JAHRESENTGELT_EURO"
        ),
        maximale_rentenpunkte_pro_jahr=_require_float(
            raw, "DRV_MAXIMALE_RENTENPUNKTE_PRO_JAHR"
        ),
        brutto_rente_steuersatz=_require_float(
            raw, "DRV_BRUTTO_RENTE_STEUERSATZ"
        ),
    )
    vbl = VblConfig(
        rente_pro_punkt_euro=_require_float(raw, "VBL_RENTE_PRO_PUNKT_EURO"),
        brutto_rente_steuersatz=_require_float(
            raw, "VBL_BRUTTO_RENTE_STEUERSATZ"
        ),
    )
    bav = BavConfig(
        auszahlung_steuersatz=_require_float(raw, "BAV_AUSZAHLUNG_STEUERSATZ"),
        einmalzahlung_steuersatz=_require_float(
            raw, "BAV_EINMALZAHLUNG_STEUERSATZ"
        ),
    )
    etf = EtfTaxConfig(
        abgeltungssteuer=_require_float(raw, "ETF_ABGELTUNGSSTEUER"),
        solidaritaetszuschlag=_require_float(raw, "ETF_SOLIDARITAETSZUSCHLAG"),
        kirchensteuer=_require_float(raw, "ETF_KIRCHENSTEUER"),
        steuerfreibetrag_euro=_require_float(raw, "ETF_STEUERFREIBETRAG_EURO"),
        teilfreistellung=_require_float(raw, "ETF_TEILFREISTELLUNG"),
    )
    klasse_i_brackets = _parse_brackets(raw, "I")
    klasse_ii_brackets = _parse_brackets(raw, "II")
    klasse_iii_brackets = _parse_brackets(raw, "III")
    inheritance_tax = InheritanceTaxConfig(
        ehegatte=InheritanceTaxRelationship(
            freibetrag_euro=_require_float(
                raw, "ERBSCHAFTSTEUER_EHEGATTE_FREIBETRAG_EURO"
            ),
            brackets=klasse_i_brackets,
        ),
        kind=InheritanceTaxRelationship(
            freibetrag_euro=_require_float(
                raw, "ERBSCHAFTSTEUER_KIND_FREIBETRAG_EURO"
            ),
            brackets=klasse_i_brackets,
        ),
        enkel=InheritanceTaxRelationship(
            freibetrag_euro=_require_float(
                raw, "ERBSCHAFTSTEUER_ENKEL_FREIBETRAG_EURO"
            ),
            brackets=klasse_i_brackets,
        ),
        elternteil=InheritanceTaxRelationship(
            freibetrag_euro=_require_float(
                raw, "ERBSCHAFTSTEUER_ELTERNTEIL_FREIBETRAG_EURO"
            ),
            brackets=klasse_i_brackets,
        ),
        klasse_ii=InheritanceTaxRelationship(
            freibetrag_euro=_require_float(
                raw, "ERBSCHAFTSTEUER_KLASSE_II_FREIBETRAG_EURO"
            ),
            brackets=klasse_ii_brackets,
        ),
        klasse_iii=InheritanceTaxRelationship(
            freibetrag_euro=_require_float(
                raw, "ERBSCHAFTSTEUER_KLASSE_III_FREIBETRAG_EURO"
            ),
            brackets=klasse_iii_brackets,
        ),
    )
    insolvency = InsolvencyConfig(
        schwelle_euro=_require_float(raw, "PRIVATINSOLVENZ_SCHWELLE_EURO"),
    )
    return FinevConfig(
        drv=drv,
        vbl=vbl,
        bav=bav,
        avd=_parse_avd(raw),
        etf=etf,
        inheritance_tax=inheritance_tax,
        insolvency=insolvency,
        est=_parse_est(raw),
        sv=_parse_sv(raw),
    )


def _require_float(raw: dict[str, Any], key: str) -> float:
    if key not in raw:
        raise KeyError(f"Config missing required key: {key}")
    value = raw[key]
    if not isinstance(value, (int, float)):
        raise ValueError(f"Config value for {key} must be a number.")
    if not math.isfinite(value):
        raise ValueError(f"Config value for {key} must be finite.")
    return float(value)


def _require_int(raw: dict[str, Any], key: str) -> int:
    value = _require_float(raw, key)
    if not value.is_integer():
        raise ValueError(f"Config value for {key} must be a whole number.")
    return int(value)


def _require_step_table(
    raw: dict[str, Any],
    key: str,
    *,
    check: Callable[[float, str], None] | None = None,
) -> StepTable:
    """Read a table whose keys are ascending whole numbers.

    ``check`` tests every value. Without it, values must be shares.
    """
    if key not in raw:
        raise KeyError(f"Config missing required key: {key}")
    table = raw[key]
    if not isinstance(table, dict) or not table:
        raise ValueError(f"Config value for {key} must be a non-empty table.")
    starts = tuple(int(start) for start in table)
    if any(a >= b for a, b in pairwise(starts)):
        raise ValueError(f"Rows of {key} must be in ascending order.")
    values = tuple(_require_float(table, start) for start in table)
    for start, value in zip(starts, values, strict=True):
        (check or _require_fraction)(value, f"{key} from {start}")
    return StepTable(starts=starts, values=values)


def _validate_avd(avd: AvdConfig) -> None:
    """Check the ranges and the order of the Altersvorsorgedepot values."""
    for name in (
        "grundzulage_stufe_1_satz",
        "grundzulage_stufe_2_satz",
        "kinderzulage_satz",
        "teilkapitalauszahlung_max_anteil",
        "ungefoerdert_steuerpflichtiger_ertragsanteil",
        "auszahlung_steuersatz",
        "teilkapitalauszahlung_steuersatz",
    ):
        _require_fraction(getattr(avd, name), f"AVD_{name.upper()}")
    for name in (
        "grundzulage_stufe_1_bis_euro",
        "gefoerderter_hoechstbeitrag_euro",
        "berufseinsteigerbonus_unter_alter",
        "hoechsteinzahlung_euro",
        "auszahlungsbeginn_min_alter",
        "auszahlungsbeginn_max_alter",
        "auszahlungsplan_ende_min_alter",
        "ungefoerdert_mindestlaufzeit_jahre",
    ):
        _require_positive(getattr(avd, name), f"AVD_{name.upper()}")
    for name in (
        "kinderzulage_max_euro",
        "berufseinsteigerbonus_euro",
        "mindesteigenbeitrag_euro",
    ):
        _require_non_negative(getattr(avd, name), f"AVD_{name.upper()}")
    if not (
        avd.grundzulage_stufe_1_bis_euro
        <= avd.gefoerderter_hoechstbeitrag_euro
        <= avd.hoechsteinzahlung_euro
    ):
        raise ValueError(
            "AVD contribution limits must be ordered: first tier, subsidised "
            "maximum, contract maximum."
        )
    if not (
        avd.auszahlungsbeginn_min_alter
        <= avd.auszahlungsbeginn_max_alter
        < avd.auszahlungsplan_ende_min_alter
    ):
        raise ValueError(
            "AVD payout ages must be ordered: earliest start, latest start, "
            "earliest plan end."
        )


def _validate_est(est: EstConfig) -> None:
    """Check the ranges and the order of the income tax values."""
    for name in (
        "zone_4_satz",
        "zone_5_satz",
        "soli_milderungssatz",
        "krankengeld_kuerzung",
    ):
        _require_fraction(getattr(est, name), f"EST_{name.upper()}")
    for name in (
        "grundfreibetrag_euro",
        "zone_2_bis_euro",
        "zone_3_bis_euro",
        "zone_4_bis_euro",
        "zone_2_quadratisch",
        "zone_2_linear",
        "zone_3_quadratisch",
        "zone_3_linear",
        "zone_3_sockel_euro",
        "zone_4_abzug_euro",
        "zone_5_abzug_euro",
        "soli_freigrenze_euro",
        "arbeitnehmer_pauschbetrag_euro",
        "renten_pauschbetrag_euro",
        "sonderausgaben_pauschbetrag_euro",
        "sonstige_vorsorge_hoechstbetrag_euro",
    ):
        _require_positive(getattr(est, name), f"EST_{name.upper()}")
    if not (
        est.grundfreibetrag_euro
        < est.zone_2_bis_euro
        < est.zone_3_bis_euro
        < est.zone_4_bis_euro
    ):
        raise ValueError("EST tariff zones must be in ascending order.")
    if (
        est.altersentlastung_satz_ab_jahr.starts
        != est.altersentlastung_hoechstbetrag_euro_ab_jahr.starts
    ):
        raise ValueError("Both EST_ALTERSENTLASTUNG tables need equal years.")


def _validate_sv(sv: SvConfig) -> None:
    """Check the ranges and the order of the social insurance values."""
    for name in (
        "rente_beitragssatz",
        "arbeitslosen_beitragssatz",
        "kranken_beitragssatz",
        "kranken_beitragssatz_ermaessigt",
        "kranken_zusatzbeitragssatz",
        "pflege_beitragssatz",
        "pflege_kinderlosenzuschlag",
        "minijob_rente_arbeitgebersatz",
        "uebergangsbereich_faktor",
    ):
        _require_fraction(getattr(sv, name), f"SV_{name.upper()}")
    for name in (
        "bemessungsgrenze_rente_monat_euro",
        "bemessungsgrenze_kranken_monat_euro",
        "minijob_grenze_monat_euro",
        "minijob_rente_mindestbasis_monat_euro",
        "uebergangsbereich_bis_monat_euro",
        "versorgungsbezuege_freibetrag_monat_euro",
    ):
        _require_positive(getattr(sv, name), f"SV_{name.upper()}")
    if not (
        sv.minijob_rente_mindestbasis_monat_euro
        < sv.minijob_grenze_monat_euro
        < sv.uebergangsbereich_bis_monat_euro
        < sv.bemessungsgrenze_kranken_monat_euro
        <= sv.bemessungsgrenze_rente_monat_euro
    ):
        raise ValueError(
            "SV monthly limits must be ordered: mini-job base, mini-job limit, "
            "transition range, health ceiling, pension ceiling."
        )


def _validate_config(config: FinevConfig) -> None:
    _require_fraction(
        config.drv.rentenabschlag_pro_jahr, "DRV_RENTENABSCHLAG_PRO_JAHR"
    )
    _require_positive(
        config.drv.rente_pro_rentenpunkt_euro, "DRV_RENTE_PRO_RENTENPUNKT_EURO"
    )
    _require_positive(
        config.drv.durchschnitts_jahresentgelt_euro,
        "DRV_DURCHSCHNITTS_JAHRESENTGELT_EURO",
    )
    _require_positive(
        config.drv.maximale_rentenpunkte_pro_jahr,
        "DRV_MAXIMALE_RENTENPUNKTE_PRO_JAHR",
    )
    _require_fraction(
        config.drv.brutto_rente_steuersatz, "DRV_BRUTTO_RENTE_STEUERSATZ"
    )

    _require_positive(
        config.vbl.rente_pro_punkt_euro, "VBL_RENTE_PRO_PUNKT_EURO"
    )
    _require_fraction(
        config.vbl.brutto_rente_steuersatz, "VBL_BRUTTO_RENTE_STEUERSATZ"
    )

    _require_fraction(
        config.bav.auszahlung_steuersatz, "BAV_AUSZAHLUNG_STEUERSATZ"
    )
    _require_fraction(
        config.bav.einmalzahlung_steuersatz, "BAV_EINMALZAHLUNG_STEUERSATZ"
    )

    _validate_avd(config.avd)
    _validate_est(config.est)
    _validate_sv(config.sv)

    if 1 - config.drv.rentenabschlag_pro_jahr * MAX_EARLY_RETIREMENT_YEARS < 0:
        raise ValueError(
            "DRV_RENTENABSCHLAG_PRO_JAHR is too high for the minimum pension age."
        )

    _require_fraction(config.etf.abgeltungssteuer, "ETF_ABGELTUNGSSTEUER")
    _require_fraction(
        config.etf.solidaritaetszuschlag, "ETF_SOLIDARITAETSZUSCHLAG"
    )
    _require_fraction(config.etf.kirchensteuer, "ETF_KIRCHENSTEUER")
    _require_non_negative(
        config.etf.steuerfreibetrag_euro, "ETF_STEUERFREIBETRAG_EURO"
    )
    _require_fraction(config.etf.teilfreistellung, "ETF_TEILFREISTELLUNG")
    _require_fraction(config.etf.effective_tax_rate, "ETF effective tax rate")
    _require_fraction(config.etf.taxable_share, "ETF taxable share")

    _require_positive(
        config.insolvency.schwelle_euro, "PRIVATINSOLVENZ_SCHWELLE_EURO"
    )

    for name, rel in [
        ("ehegatte", config.inheritance_tax.ehegatte),
        ("kind", config.inheritance_tax.kind),
        ("enkel", config.inheritance_tax.enkel),
        ("elternteil", config.inheritance_tax.elternteil),
        ("klasse_ii", config.inheritance_tax.klasse_ii),
        ("klasse_iii", config.inheritance_tax.klasse_iii),
    ]:
        _require_non_negative(
            rel.freibetrag_euro, f"ERBSCHAFTSTEUER {name} freibetrag"
        )
        for attr in (
            "bis_75k",
            "bis_300k",
            "bis_600k",
            "bis_6m",
            "bis_13m",
            "bis_26m",
            "ueber_26m",
        ):
            _require_fraction(
                getattr(rel.brackets, attr),
                f"ERBSCHAFTSTEUER {name} bracket {attr}",
            )


def _require_fraction(value: float, name: str) -> None:
    if not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1 (inclusive).")


def _require_positive(value: float, name: str) -> None:
    if value <= 0:
        raise ValueError(f"{name} must be greater than 0.")


def _require_non_negative(value: float, name: str) -> None:
    if value < 0:
        raise ValueError(f"{name} must be non-negative.")
