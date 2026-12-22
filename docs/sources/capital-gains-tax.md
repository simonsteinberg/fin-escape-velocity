# Sources: Capital-gains tax

Evidence for the tax on ETF sales and on the interest of Cash. The rules are described in
[specs/etf-and-tax.md](../specs/etf-and-tax.md), the values are the `ETF_*` keys in
[`config.json`](../../src/finev/config.json).

All pages were retrieved on **2026-12-22**.

**Interest is capital income, [§ 20 Abs. 1 Nr. 7
EStG](https://www.gesetze-im-internet.de/estg/__20.html)**

> Erträge aus sonstigen Kapitalforderungen jeder Art, wenn die Rückzahlung des Kapitalvermögens
> oder ein Entgelt für die Überlassung des Kapitalvermögens zur Nutzung zugesagt oder geleistet
> worden ist

**Saver's allowance, [§ 20 Abs. 9 Satz 1
EStG](https://www.gesetze-im-internet.de/estg/__20.html)**. It covers all capital income
together, so ETF gains and interest share it:

> Bei der Ermittlung der Einkünfte aus Kapitalvermögen ist als Werbungskosten ein Betrag von
> 1 000 Euro abzuziehen (Sparer-Pauschbetrag)

**Rate, [§ 32d Abs. 1 Satz 1 EStG](https://www.gesetze-im-internet.de/estg/__32d.html)**

> Die Einkommensteuer für Einkünfte aus Kapitalvermögen, die nicht unter § 20 Absatz 8 fallen,
> beträgt 25 Prozent.

**Withheld from the interest, [§ 43 Abs. 1 Satz 1
EStG](https://www.gesetze-im-internet.de/estg/__43.html)**. Number 7 of the list is the capital
income of § 20 Abs. 1 Nr. 7, for example from a German bank:

> wird die Einkommensteuer durch Abzug vom Kapitalertrag (Kapitalertragsteuer) erhoben

The tax arises when the interest is paid ([§ 44 Abs. 1 Satz 2
EStG](https://www.gesetze-im-internet.de/estg/__44.html)):

> Die Kapitalertragsteuer entsteht in dem Zeitpunkt, in dem die Kapitalerträge dem Gläubiger
> zufließen.

**Voluntary members of the health insurance** pay contributions on interest. The catalog of
income for § 240 SGB V lists "Zinsen aus Kapitalvermögen" with "ja", and only 51 EUR a year are
deducted. Links and quotes are in [income-tax.md](income-tax.md) under "Voluntary members".

## Not from a source

- **Monthly interest and the year of age as tax year** are simplifications of the forecast.
- **Negative interest** does not lower the taxable interest of another account. This is a
  cautious assumption.
