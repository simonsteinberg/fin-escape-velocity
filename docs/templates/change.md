# <Change>

<!-- Copy to docs/changes/<short-name>.md. Keep it to about one page. It is not
updated after the merge: the area specs describe the current state. The
examples are made up: replace them. -->

## Why

The problem and who has it, in two or three sentences.

> Accounts with a monthly fee look better in the forecast than they are.

## Requirements added, changed or removed

List the IDs. The full text belongs in the area spec.

> - Added: FEE-01 (the monthly fee is deducted after the growth step)
> - Changed: none
> - Removed: none

## Decisions and rejected alternatives

What was chosen, what was not, and the trade-off.

> Fixed fee per month. A percentage fee was rejected: it needs a second input
> and few accounts use it.

## Open questions

What still needs an answer, and from whom. Write "none" if all is clear.

> Should a fee continue when the balance is zero?

## Tasks

Small steps in order, each one verifiable.

> - [ ] Add FEE-01 to the area spec
> - [ ] Write the failing test, marked with `@pytest.mark.spec("FEE-01")`
> - [ ] Deduct the fee in the engine
