# <Area>

<!-- Copy to docs/specs/<area>.md and add the file and its ID prefix to
docs/specs/README.md. Leave out a heading that has no content. The examples
are made up: replace them. -->

## Purpose

One or two sentences: what this area covers.

> The fee an account charges each month.

## Inputs and defaults

Each input with its default and allowed range, and the `config.json` keys used.

> | Field | Default | Notes |
> |---|---|---|
> | Monthly fee | 0 EUR | Must be ≥ 0. |

## Rules

How the result is calculated: formulas, order of steps, special cases.

> `balance = balance − fee`, after the growth step. The balance never falls
> below zero.

## Decisions

Optional. One line per decision: what was rejected and why, so that nobody proposes
it again.

> - **Rejected: a fee that depends on the balance.** It needs a second input, and the
>   flat fee is easier to explain.

## Requirements

One testable statement per ID. Take the next free number and never reuse one.
Each needs a test with the marker `@pytest.mark.spec("<ID>")`.

> - **FEE-01** The system SHALL deduct the monthly fee after the growth step.
>   - **Given** a balance of 1,000 EUR, no growth and a fee of 5 EUR
>   - **When** the forecast runs for 12 months
>   - **Then** the balance is 940 EUR

## Out of scope

What this area leaves out on purpose.

> Fees that depend on the balance.

## Sources

Link the source of every legal or technical figure, kept in `docs/sources/`.

> `docs/sources/account-fees.md`
