# Sources: Income tax and social contributions

Evidence for the `EST_*` and `SV_*` values in [`config.json`](../../src/finev/config.json)
and the rules in [`income_tax.py`](../../src/finev/income_tax.py),
[`social_insurance.py`](../../src/finev/social_insurance.py) and
[`net_pay.py`](../../src/finev/net_pay.py). The rules themselves are described in
[specs/income-tax.md](../specs/income-tax.md).

All pages were retrieved on **2026-12-20**, except where another date is given. All values are those of **2026**. Statutes
are quoted from <https://www.gesetze-im-internet.de>, where one page holds one section,
for example <https://www.gesetze-im-internet.de/estg/__32a.html>.

## Income tax law (EStG, SolzG)

**Tariff, [§ 32a Abs. 1 EStG](https://www.gesetze-im-internet.de/estg/__32a.html)**

> bis 12 348 Euro (Grundfreibetrag): 0;
>
> von 12 349 Euro bis 17 799 Euro: (914,51 • y + 1 400) • y;
>
> von 17 800 Euro bis 69 878 Euro: (173,10 • z + 2 397) • z + 1 034,87;
>
> von 69 879 Euro bis 277 825 Euro: 0,42 • x – 11 135,63;
>
> von 277 826 Euro an: 0,45 • x – 19 470,38.

> Der sich ergebende Steuerbetrag ist auf den nächsten vollen Euro-Betrag abzurunden.

**Splitting, § 32a Abs. 5 EStG**

> das Zweifache des Steuerbetrags, der sich für die Hälfte ihres gemeinsam zu
> versteuernden Einkommens nach Absatz 1 ergibt (Splitting-Verfahren)

**Solidarity surcharge, [§ 3 Abs. 3](https://www.gesetze-im-internet.de/solzg_1995/__3.html)
and [§ 4 SolzG](https://www.gesetze-im-internet.de/solzg_1995/__4.html)**

> in den Fällen des § 32a Absatz 5 und 6 des Einkommensteuergesetzes 40 700 Euro,

> in anderen Fällen 20 350 Euro

> Der Solidaritätszuschlag beträgt 5,5 Prozent der Bemessungsgrundlage. Er beträgt nicht
> mehr als 11,9 Prozent des Unterschiedsbetrages

**Lump sums, [§ 9a](https://www.gesetze-im-internet.de/estg/__9a.html) and
[§ 10c EStG](https://www.gesetze-im-internet.de/estg/__10c.html)**

> ein Arbeitnehmer-Pauschbetrag von 1 230 Euro;

> ein Pauschbetrag von insgesamt 102 Euro.

> wird ein Pauschbetrag von 36 Euro abgezogen (Sonderausgaben-Pauschbetrag)

The 102 euros belong to income under § 22 Nr. 1, 1a and 5 EStG together. They and the
1 230 euros are deducted only up to the income.

**Deductible contributions, [§ 10 EStG](https://www.gesetze-im-internet.de/estg/__10.html)**

Absatz 1 Nr. 2 covers pension contributions, Nr. 3 basic health and care insurance, and
Nr. 3a the rest, including unemployment insurance. On the health contribution of people
who can claim sick pay:

> ist der jeweilige Beitrag um 4 Prozent zu vermindern

> Der Höchstbetrag beträgt 1 900 Euro bei Steuerpflichtigen, die ganz oder teilweise ohne
> eigene Aufwendungen einen Anspruch auf vollständige oder teilweise Erstattung oder
> Übernahme von Krankheitskosten haben

> Übersteigen die Vorsorgeaufwendungen im Sinne des Absatzes 1 Nummer 3 die nach den Sätzen
> 1 bis 3 zu berücksichtigenden Vorsorgeaufwendungen, sind diese abzuziehen und ein Abzug
> von Vorsorgeaufwendungen im Sinne des Absatzes 1 Nummer 3a scheidet aus.

**State pension, [§ 22 Nr. 1 Satz 3 Buchst. a EStG](https://www.gesetze-im-internet.de/estg/__22.html)**

The tables `EST_BESTEUERUNGSANTEIL_AB_RENTENBEGINN_JAHR` (double letter aa) and
`EST_ERTRAGSANTEIL_AB_RENTENBEGINN_ALTER` (double letter bb) were read from this page by a
script.

> Der der Besteuerung unterliegende Anteil ist nach dem Jahr des Rentenbeginns und dem in
> diesem Jahr maßgebenden Prozentsatz aus der nachstehenden Tabelle zu entnehmen

> Der Unterschiedsbetrag zwischen dem Jahresbetrag der Rente und dem der Besteuerung
> unterliegenden Anteil der Rente ist der steuerfreie Teil der Rente.

> Regelmäßige Anpassungen des Jahresbetrags der Rente führen nicht zu einer Neuberechnung
> und bleiben bei einer Neuberechnung außer Betracht.

**Occupational pensions and subsidised payouts, § 22 Nr. 5 EStG**

Satz 1 taxes "Leistungen aus Altersvorsorgeverträgen, Pensionsfonds, Pensionskassen und
Direktversicherungen" in full. Satz 2 makes an exception for the part that does not come
from untaxed or subsidised contributions. A lifelong pension from that part is taxed by the
Ertragsanteil:

> Soweit die Leistungen nicht auf Beiträgen, auf die § 3 Nummer 63, 63a, § 10a, Abschnitt
> XI oder Abschnitt XII angewendet wurden

> ist bei lebenslangen Renten sowie bei Berufsunfähigkeits-, Erwerbsminderungs- und
> Hinterbliebenenrenten Nummer 1 Satz 3 Buchstabe a entsprechend anzuwenden

**Relief for people above 64, [§ 24a EStG](https://www.gesetze-im-internet.de/estg/__24a.html)**

> ein nach einem Prozentsatz ermittelter Betrag des Arbeitslohns und der positiven Summe der
> Einkünfte, die nicht solche aus nichtselbständiger Arbeit sind

Satz 2 lists what does not count. Nr. 2 is the state pension, Nr. 5 the payouts taxed with
the Ertragsanteil. Nr. 1 (Versorgungsbezüge), Nr. 3 and Nr. 4 concern income that the
calculator does not have.

> Einkünfte aus Leibrenten im Sinne des § 22 Nummer 1 Satz 3 Buchstabe a;

> Einkünfte im Sinne des § 22 Nummer 5 Satz 2 Buchstabe a.

> Im Fall der Zusammenveranlagung von Ehegatten zur Einkommensteuer sind die Sätze 1 bis 3
> für jeden Ehegatten gesondert anzuwenden.

The tables `EST_ALTERSENTLASTUNG_SATZ_AB_JAHR` and
`EST_ALTERSENTLASTUNG_HOECHSTBETRAG_EURO_AB_JAHR` were read from this page by a script. Their
year is "das auf die Vollendung des 64. Lebensjahres folgende Kalenderjahr".

The wage counts before the 1 230 euros, because the law says "Arbeitslohn". Payouts count as
"Einkünfte", so after the 102 euros. R 24a EStR deducts these from the life annuities first
([edition of 2008 at
Haufe](https://www.haufe.de/id/norm/einkommensteuer-richtlinien-2008-r-24a-altersentlastungsbetrag-HI2091538_p24a.html);
the official page could not be reached). It also rounds the relief up to whole euros, which
the calculator does not do.

**Allowance for civil service pensions, [§ 19 Abs. 2
EStG](https://www.gesetze-im-internet.de/estg/__19.html).** For a start in 2026 the table gives
12,8 percent, at most 960 euros, and 288 euros on top. Not modelled.

**Mini-job, [§ 40a Abs. 2 EStG](https://www.gesetze-im-internet.de/estg/__40a.html)**

> einheitlichen Pauschsteuersatz in Höhe von insgesamt 2 Prozent des Arbeitsentgelts

The employer owes this tax, and the employee does not declare the wage.

## Social insurance law (SGB)

**Rates**

| Value | Source |
|---|---|
| Health 14.6% | [§ 241 SGB V](https://www.gesetze-im-internet.de/sgb_5/__241.html), for state pensions [§ 247 SGB V](https://www.gesetze-im-internet.de/sgb_5/__247.html) |
| Health 14.0% without a claim to sick pay | [§ 243 SGB V](https://www.gesetze-im-internet.de/sgb_5/__243.html). With a full old-age pension the claim ends ([§ 50 Abs. 1 SGB V](https://www.gesetze-im-internet.de/sgb_5/__50.html)). Occupational pensions keep the general rate ([§ 248 SGB V](https://www.gesetze-im-internet.de/sgb_5/__248.html)). |
| Average additional health rate 2.9% | [Notice of the Federal Ministry of Health, BAnz AT 10.11.2025 B7](https://www.bundesanzeiger.de/pub/publication/oUJYVk8GYRXybnb9Y4h/content/oUJYVk8GYRXybnb9Y4h/BAnz%20AT%2010.11.2025%20B7.pdf?inline=) |
| Care 3.6% | [§ 1 PBAV 2025](https://www.gesetze-im-internet.de/pbav_2025/__1.html) |
| Care surcharge for the childless 0.6 points | [§ 55 Abs. 3 SGB XI](https://www.gesetze-im-internet.de/sgb_11/__55.html) |
| Unemployment 2.6% | [§ 341 SGB III](https://www.gesetze-im-internet.de/sgb_3/__341.html) |
| Pension 18.6% and transition factor 0.6619 | [Notice of the Federal Ministry of Labour, BAnz AT 18.12.2025 B5](https://bundesanzeiger.de/pub/publication/tEVvKJtcxc4VdUgfyAg/content/tEVvKJtcxc4VdUgfyAg/BAnz%20AT%2018.12.2025%20B5.pdf?inline=) |

**Limits.** The [fact sheet 2026 of the
GKV-Spitzenverband](https://www.gkv-spitzenverband.de/media/dokumente/service/20260101-faktenblatt-rechengroessen-beitragsrecht.pdf)
lists the ceilings (8.450,00 and 5.812,50 a month), the mini-job limit (603,00), the end of
the transition range (2.000,00), the limit and allowance for occupational pensions (197,75
each), the minimum base of a mini-job (175,00) and that of voluntary members (1.318,33). It also confirms the rates above.

**Who pays what share**

- Employees pay half: [§ 249 Abs. 1 SGB V](https://www.gesetze-im-internet.de/sgb_5/__249.html)
  ("jeweils zur Hälfte"), [§ 58 Abs. 1 SGB XI](https://www.gesetze-im-internet.de/sgb_11/__58.html)
  and [§ 346 Abs. 1 SGB III](https://www.gesetze-im-internet.de/sgb_3/__346.html).
- State pension: half of the health contribution, additional rate included
  ([§ 249a SGB V](https://www.gesetze-im-internet.de/sgb_5/__249a.html)), but the whole care
  contribution ([§ 59 Abs. 1 SGB XI](https://www.gesetze-im-internet.de/sgb_11/__59.html)):

  > die Beiträge aus der Rente der gesetzlichen Rentenversicherung sind von dem Mitglied
  > allein zu tragen

- Occupational pensions: all of it
  ([§ 250 Abs. 1 SGB V](https://www.gesetze-im-internet.de/sgb_5/__250.html)).

**What counts as an occupational pension,
[§ 229 Abs. 1 Satz 1 Nr. 5 SGB V](https://www.gesetze-im-internet.de/sgb_5/__229.html)**

> Renten der betrieblichen Altersversorgung einschließlich der Zusatzversorgung im
> öffentlichen Dienst und der hüttenknappschaftlichen Zusatzversorgung; außer Betracht
> bleiben Leistungen aus Altersvorsorgevermögen im Sinne des § 92 des
> Einkommensteuergesetzes

So VBL and bAV payouts count however they are taxed. Altersvorsorgedepot payouts are free
for pensioners with compulsory insurance, see also
[altersvorsorgedepot.md](altersvorsorgedepot.md).

**Limit and allowance, [§ 226 Abs. 2 SGB V](https://www.gesetze-im-internet.de/sgb_5/__226.html)**

> ein Freibetrag in Höhe von einem Zwanzigstel der monatlichen Bezugsgröße nach § 18 des
> Vierten Buches abzuziehen

This is Satz 2. For care insurance
[§ 57 Abs. 1 SGB XI](https://www.gesetze-im-internet.de/sgb_11/__57.html) refers to
"§ 226 Absatz 1, 2 Satz 1 und 3" only, so care insurance has the limit but no allowance.

**Order of the kinds of income at the ceiling,
[§ 238 SGB V](https://www.gesetze-im-internet.de/sgb_5/__238.html).** The state pension
comes first, then the occupational pension.

**Allowance before the ceiling.** The [leaflet of the Techniker Krankenkasse for paying
offices](https://tk.de/resource/blob/2033348/a873ac6abb8ad3d0dc3be9fee005beb7/beratungsblatt-zahlstellenverfahren-data.pdf)
(02/2026) deducts the allowance first and then applies the ceiling. In its example 2 the state
pension is 4.312,50 euros, so 1.500 euros are left below the ceiling, and the occupational
pension is 1.800 euros:

> Da das Ergebnis den VB-max von 1.500 Euro übersteigt, hat der Freibetrag keine Auswirkung
> auf die Beiträge.

This is the practice of a health fund and not a statute. The tests check the example.

**Transition range, [§ 20 Abs. 2 and 2a SGB IV](https://www.gesetze-im-internet.de/sgb_4/__20.html)**

> die regelmäßig 2 000 Euro im Monat nicht übersteigen

The two formulas are pictures on the page. With wage AE, limit G and factor F, the total
base is `F·G + (2000/(2000−G) − G/(2000−G)·F)·(AE−G)` and the base of the employee's share
is `2000/(2000−G)·(AE−G)`. The childless surcharge is computed on the total base and paid
by the employee. Both are confirmed by the tables of the
[DRV lexicon](https://www.deutsche-rentenversicherung.de/DRV/DE/Experten/Arbeitgeber-und-Steuerberater/summa-summarum/Lexikon/U/uebergangsbereich.html)
and by example 8 of the
[joint circular of 20.12.2022](https://www.deutsche-rentenversicherung.de/SharedDocs/Downloads/DE/Fachliteratur_Kommentare_Gesetzestexte/summa_summarum/rundschreiben/2022/beschaeftigungen_im_uebergangsbereich_20_12_2022.pdf?__blob=publicationFile&v=3).
The tests check both.

**Mini-job.** It is insured in the pension insurance unless the employee opts out
([§ 6 Abs. 1b SGB VI](https://www.gesetze-im-internet.de/sgb_6/__6.html)):

> werden auf Antrag von der Versicherungspflicht befreit

The employer pays 15 percent of the wage, the employee the rest of the 18.6 percent
([§ 168 Abs. 1 Nr. 1b SGB VI](https://www.gesetze-im-internet.de/sgb_6/__168.html)), on at
least 175 euros ([§ 163 Abs. 8 SGB VI](https://www.gesetze-im-internet.de/sgb_6/__163.html)):

> mindestens jedoch der Betrag in Höhe von 175 Euro

**After the regular retirement age.** With a full old-age pension a job is free of pension
contributions ([§ 5 Abs. 4 Nr. 1 SGB VI](https://www.gesetze-im-internet.de/sgb_6/__5.html)):

> nach Ablauf des Monats, in dem die Regelaltersgrenze erreicht wurde, eine Vollrente wegen
> Alters beziehen

The employee pays no unemployment insurance from that age on (§ 346 Abs. 3 SGB III).

**Pension points in the transition range** come from the actual wage and not from the
reduced base ([§ 70 Abs. 1a SGB VI](https://www.gesetze-im-internet.de/sgb_6/__70.html)).

**Not modelled: the health ceiling rises once more in 2027** than by its yearly
adjustment ([§ 223 SGB V](https://www.gesetze-im-internet.de/sgb_5/__223.html)).

### Used by the forecast (retrieved on 2026-12-22)

**One-time payments, [§ 229 Abs. 1 Satz 3 SGB V](https://www.gesetze-im-internet.de/sgb_5/__229.html)**

> gilt ein Einhundertzwanzigstel der Leistung als monatlicher Zahlbetrag der
> Versorgungsbezüge, längstens jedoch für einhundertzwanzig Monate.

**Pensions next to a job, [§ 230 SGB V](https://www.gesetze-im-internet.de/sgb_5/__230.html)**

> Erreicht das Arbeitsentgelt nicht die Beitragsbemessungsgrenze, werden nacheinander der
> Zahlbetrag der Versorgungsbezüge und das Arbeitseinkommen des Mitglieds bis zur
> Beitragsbemessungsgrenze berücksichtigt.

> wird getrennt von den übrigen Einnahmearten bis zur Beitragsbemessungsgrenze
> berücksichtigt.

The second sentence is about the state pension, so it has a ceiling of its own.

**Several mini-jobs, [§ 8 Abs. 2 SGB IV](https://www.gesetze-im-internet.de/sgb_4/__8.html)**

> sind mehrere geringfügige Beschäftigungen nach Nummer 1 oder Nummer 2 sowie geringfügige
> Beschäftigungen nach Nummer 1 mit Ausnahme einer geringfügigen Beschäftigung nach Nummer 1
> und nicht geringfügige Beschäftigungen zusammenzurechnen.

**Voluntary members** pay on their whole income. The rules follow from
[§ 240 SGB V](https://www.gesetze-im-internet.de/sgb_5/__240.html), which sets the minimum in Abs. 4 Satz 1:

> gilt für den Kalendertag mindestens der neunzigste Teil der monatlichen Bezugsgröße.

They pay the whole contribution
([§ 250 Abs. 2 SGB V](https://www.gesetze-im-internet.de/sgb_5/__250.html)): "tragen den Beitrag allein".

The [uniform principles of the GKV-Spitzenverband for self-paying
members](https://www.gkv-spitzenverband.de/media/dokumente/krankenversicherung/grundprinzipien/finanzierung/beitragsbemessung/2025-01-01-einheitliche-grundsaetze-zur-beitragsbemessung-freiwilliger-mitglieder-stand-01-01-2025.pdf)
(as of 01.01.2025) add:

- § 3 Abs. 1b: "Als Werbungskosten ist bei Einnahmen aus Kapitalvermögen ein Betrag von 51
  Euro pro Kalenderjahr zu berücksichtigen".
- § 3 Abs. 4: "§ 226 Absatz 2 SGB V gilt nicht". So occupational pensions have no allowance.
- § 5 Abs. 2 Satz 4: capital income counts with "der innerhalb des zuletzt nachgewiesenen
  Kalenderjahres zugeflossene Betrag, geteilt durch die Zahl der Kalendermonate".
- § 5 Abs. 4: 1/120 of a one-time payment counts "vom Zeitpunkt des auf die Auszahlung
  folgenden Monats".
- Occupational pensions are charged at the general health rate (14.6% plus the additional
  rate), other income without a claim to sick pay at the reduced rate (14.0% plus the
  additional rate).

The [catalog of income for § 240
SGB V](https://www.gkv-spitzenverband.de/media/dokumente/krankenversicherung/grundprinzipien/finanzierung/beitragsbemessung/2026-05-26-katalog-einnahmen-beitragsrechtliche-bewertung-240-sgb-v-bf.pdf)
(26.05.2026) lists a mini-job as "zur Krankenversicherung: nein" and "zur Pflegeversicherung:
ja", interest ("Zinsen aus Kapitalvermögen") as "ja", fund income as "ja, unter
Berücksichtigung der §§ 20 und 56 Abs. 6 InvStG", and pensions
and one-time payments of a Riester pension insurance as "ja". An Altersvorsorgedepot is not in
the list; the forecast treats its payouts like the latter.
[§ 20 Abs. 1 InvStG](https://www.gesetze-im-internet.de/invstg_2018/__20.html): "Steuerfrei sind bei Aktienfonds 30 Prozent
der Erträge".

**Compulsory insurance of pensioners** needs nine tenths of the second half of the working
life as a member (§ 5 Abs. 1 Nr. 11 SGB V). The forecast assumes that this is fulfilled.

## VBL

[Tax questions on the insurance
statement](https://www.vbl.de/de/-/steuerrechtliche-fragen-zum-versicherungsnachweis):

> Beruht die Betriebsrente auf Umlagen und Beiträgen, die pauschal bzw. individuell
> versteuert worden sind, sind diese insoweit nur mit dem sogenannten Ertragsanteil zu
> versteuern

The part from untaxed or Riester-subsidised contributions is taxed in full. The employee's
own share of the Umlage is always paid from taxed income. The employer's share is untaxed
only up to a limit, since 2025 4 percent of the pension ceiling
([§ 3 Nr. 56 EStG](https://www.gesetze-im-internet.de/estg/__3.html)). The VBL states the
two parts in the yearly statement of benefits (Leistungsmitteilung).

## Official calculator

The tests compare tax, surcharge and marginal rates with the
[income tax calculator of the Federal Ministry of
Finance](https://www.bmf-steuerrechner.de/ekst/eingabeformekst.xhtml) for 2026, for single
and joint assessment.

## Not from a source

- **The factor on the euro limits** (`index`) is a planning assumption. The law sets the
  limits year by year.
