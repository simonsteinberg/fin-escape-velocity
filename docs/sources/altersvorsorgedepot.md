# Sources: Altersvorsorgedepot

Evidence for the `AVD_*` values in [`config.json`](../../src/finev/config.json)
and the rules in [`altersvorsorge.py`](../../src/finev/altersvorsorge.py). How
the forecast applies them is described in
[specs/altersvorsorgedepot.md](../specs/altersvorsorgedepot.md).

All pages were retrieved on **2026-12-19**. The promulgated law takes precedence
over every other source. Drafts and older web pages name different rates.

## Law

### Altersvorsorgereformgesetz

BGBl. 2026 I Nr. 156 of 29 May 2026,
<https://www.recht.bund.de/bgbl/1/2026/156/regelungstext.pdf>. Articles 2 and 6
quoted here are in force from 1 January 2027 (Artikel 14 Abs. 2). Article 3,
in force from 2028, changes no amount used here.

**Basic allowance and bonus, § 84 EStG** (Artikel 2 Nr. 7)

> Zulageberechtigte nach § 79 Satz 1 erhalten jährlich als Grundzulage
> 1. 50 Prozent der im Beitragsjahr bis zu einer Höhe von 360 Euro geleisteten
>    Altersvorsorgebeiträge (§ 82) und
> 2. 25 Prozent der im Beitragsjahr in einer Höhe von 360,01 Euro bis zu einer
>    Höhe von 1 800 Euro geleisteten Altersvorsorgebeiträge.
>
> Für Zulageberechtigte nach § 79 Satz 1, die zu Beginn des Beitragsjahres
> (§ 88) das 25. Lebensjahr noch nicht vollendet haben, erhöht sich die
> Grundzulage nach Satz 1 um einmalig 200 Euro.

**Child allowance, § 85 EStG** (Artikel 2 Nr. 8)

> Für jedes Kind, für das gegenüber dem Zulageberechtigten Kindergeld festgesetzt
> wird, beträgt die Kinderzulage jährlich 100 Prozent der im Beitragsjahr bis zu
> einer Höhe von 1 800 Euro geleisteten Altersvorsorgebeiträge (§ 82); die
> Kinderzulage beträgt jedoch höchstens 300 Euro pro Kind.

**Minimum own contribution, § 86 EStG** (Artikel 2 Nr. 9)

> Die Grundzulage nach § 84 Satz 1 und 2 sowie die Kinderzulage nach § 85 werden
> ab dem Beitragsjahr 2027 nur gewährt, wenn der Zulageberechtigte einen
> Mindesteigenbeitrag von 120 Euro leistet.

**Deduction, § 10a Abs. 1 EStG** (Artikel 2 Nr. 1)

> In der inländischen gesetzlichen Rentenversicherung Pflichtversicherte können
> Altersvorsorgebeiträge (§ 82) jährlich bis zu 1 800 Euro zuzüglich der dafür
> nach Abschnitt XI zustehenden Zulage als Sonderausgaben abziehen

**Payout start, § 1 Abs. 1 Nr. 2 AltZertG** (Artikel 6 Nr. 1)

> nicht vor Vollendung des 65. Lebensjahres oder nicht vor einer vor Vollendung
> des 65. Lebensjahres beginnenden Leistung aus einem gesetzlichen
> Alterssicherungssystem des Vertragspartners sowie nicht erstmals nach
> Vollendung des 70. Lebensjahres des Vertragspartners

**Payout plan, § 1 Abs. 1 Nr. 4 Buchstabe b AltZertG**

> aa) der frühestens mit der Vollendung des 85. Lebensjahres endet,
>
> bb) bei dem die Höhe der monatlichen Auszahlung am Beginn der Auszahlungsphase
> und danach wiederkehrend zu Stichtagen in gleichem zeitlichen Abstand von bis zu
> drei Jahren neu festgelegt wird, indem jeweils mindestens 80 Prozent des am
> Stichtag verbleibenden Kapitals durch die Anzahl der Monate vom Stichtag bis zum
> Ende der Laufzeit des Auszahlungsplans dividiert wird, und
>
> cc) bei dem zusammen mit einer am Ende der Laufzeit fälligen Auszahlung ein
> etwaiges Restkapital ausgezahlt wird;

**One-time payment, § 1 Abs. 1 Nr. 4 AltZertG**

> bis zu 30 Prozent des zu Beginn der Auszahlungsphase zur Verfügung stehenden
> Kapitals kann an den Vertragspartner außerhalb der monatlichen Leistungen
> ausgezahlt werden

**Contribution maximum, § 1 Abs. 1 Nr. 5 AltZertG**

> in der die jährliche Einzahlung der Altersvorsorgebeiträge auf 6 840 Euro
> begrenzt wird; die Altersvorsorgezulage, die Erträge [...] werden hierbei nicht
> berücksichtigt;

**Two contracts, § 82 Abs. 5 EStG** (Artikel 2 Nr. 6)

> Hat der Steuerpflichtige nach dem 31. Dezember 2026 mehr als zwei
> Altersvorsorgeverträge [...] abgeschlossen, so werden die geleisteten Beiträge
> ab dem dritten dieser abgeschlossenen Verträge nicht mehr als
> Altersvorsorgebeiträge [...] behandelt.

### Consolidated EStG

§ 10a EStG from 2027, version published by the Deutsche Rentenversicherung
(<https://rvrecht.deutsche-rentenversicherung.de>):

> (Abs. 1 Satz 6) Bei der Ermittlung der dem Steuerpflichtigen zustehenden Zulage
> nach Satz 1 bleibt die Erhöhung der Grundzulage nach § 84 Satz 2 außer Betracht.
>
> (Abs. 2 Satz 1 und 2) Ist der Sonderausgabenabzug nach Absatz 1 für den
> Steuerpflichtigen günstiger als der Anspruch auf die Zulage nach Abschnitt XI,
> erhöht sich die unter Berücksichtigung des Sonderausgabenabzugs ermittelte
> tarifliche Einkommensteuer um den Anspruch auf Zulage. In den anderen Fällen
> scheidet der Sonderausgabenabzug aus.

§ 22 Nr. 5 EStG, <https://www.gesetze-im-internet.de/estg/__22.html>. Satz 1
makes payouts from Altersvorsorgeverträge taxable income. Satz 2 covers the part
that does not rest on subsidised contributions:

> c) unterliegt bei anderen Leistungen der Unterschiedsbetrag zwischen der
> Leistung und der Summe der auf sie entrichteten Beiträge der Besteuerung; § 20
> Absatz 1 Nummer 6 Satz 2 gilt entsprechend.

§ 20 Abs. 1 Nr. 6 Satz 2 EStG,
<https://www.gesetze-im-internet.de/estg/__20.html>:

> Wird die Versicherungsleistung nach Vollendung des 60. Lebensjahres des
> Steuerpflichtigen und nach Ablauf von zwölf Jahren seit dem Vertragsabschluss
> ausgezahlt, ist die Hälfte des Unterschiedsbetrags anzusetzen.

## Ministry and government pages

- Bundesministerium der Finanzen, FAQ,
  <https://www.bundesfinanzministerium.de/Content/DE/FAQ/reform-der-privaten-altersvorsorge.html>:
  confirms the tiers, the child allowance, the 120 EUR minimum, the 6,840 EUR
  maximum, the start between 65 and 70, the plan to at least 85 and the 30%
  one-time payment. It states that contributions without any allowance or tax
  advantage count as not subsidised, that only half the gain on them is taxed
  after more than twelve contract years, that the age limit for this is 62 for
  contracts signed after 2011, and that the payouts are free of health and care
  insurance contributions for people compulsorily insured there.
- The ministry's brochure,
  <https://www.bundesfinanzministerium.de/Content/DE/Downloads/Broschueren_Bestellservice/reform-der-privaten-altersvorsorge.pdf>:
  repeats the allowance figures.
- Bundesregierung, FAQ "Private Altersvorsorge wird attraktiver" (16 November
  2026): confirms 50 and 25 cents per euro, 540 EUR, 300 EUR per child, 200 EUR
  bonus, 6,840 EUR maximum and the start on 1 January 2027.

## Broker pages

- Scalable Capital, <https://de.scalable.capital/altersvorsorgedepot>: names a tax
  refund of up to 497 EUR for 1,800 EUR own contribution, 540 EUR allowance, 42%
  marginal rate and 5.5% Soli. `tests/finev/test_altersvorsorge.py` reproduces it.
- Scalable Capital help,
  <https://help.scalable.capital/altersvorsorgedepot-bad26aed>: payout from 65 to
  70, up to 30% at once, plan to at least 85 that pays out the whole balance;
  subsidy per person, not per product; the allowance stays in the depot while the
  extra tax relief comes through the tax assessment.
- Trade Republic press release,
  <https://assets.traderepublic.com/assets/files/PressRelease_AVD_DE_DE.pdf>:
  names up to 540 EUR a year, up to 300 EUR per child, a one-time 200 EUR bonus
  and tax-free investing until retirement. The product page
  <https://traderepublic.com/de-de/altersvorsorgedepot> answered with a 404 on the
  retrieval date, so nothing here relies on it.

## Not from a source

These are planning assumptions of this app, not statutory figures:

- `AVD_AUSZAHLUNG_STEUERSATZ` (16%) matches the default the app already uses for
  the state pension and VBLklassik.
- `AVD_TEILKAPITALAUSZAHLUNG_STEUERSATZ` (30%) is higher because the one-time
  payment adds a large income to a single year. The right value depends on the
  size of the payment and the other income of that year.
- The 6% default gain rate is the one the app uses for an ETF.
