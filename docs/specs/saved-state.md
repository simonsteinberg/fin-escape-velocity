# Saved state and settings profiles

## Purpose

What the web app stores on disk: the autosaved working state and the named settings
profiles.

## Rules

### Autosaved working state

The current working state is autosaved to a local JSON cache
(`.cache/finev/wealth_state.json`, or `WEALTH_APP_STATE_PATH`) after every
successful forecast. Deleting an asset is saved even when the remaining inputs
are invalid, so the deleted row does not return on reload.

If this file is damaged (not a JSON object, or a value of the wrong type), the
app starts with the default values and says so. It first renames the file to
`wealth_state.damaged.json` in the same folder, because the next autosave would
replace it. Later damaged files get a number (`wealth_state.damaged-2.json` and
so on), so no kept file is ever replaced. The message stays until the user closes
it, and it waits for the first page that a browser really opens.

If the file cannot be read (for example no permission) or cannot be renamed, the
app leaves it in place and turns autosave off for that page. Reset then keeps the
file, and the language cannot be switched, because that needs a reload.

A Cash row marked as a Notgroschen that was saved before the buffer amount existed
loads with its current balance as the amount
([notgroschen.md](notgroschen.md#inputs-and-defaults)).

A bAV row saved with one of the old strategies loads with the matching payout option, in
the autosaved state and in profiles ([bav.md](bav.md#rules)).

A part-time income saved after taxes loads as a gross income
([part-time-income.md](part-time-income.md#decisions)). The gross amount is saved under a new
name, so the conversion happens only once. The tax rates of older rows and their scenario
values are dropped, because the forecast calculates the tax ([income-tax.md](income-tax.md#use-in-the-forecast)).
The inputs for the tax that an older state does not have load as single, no income of a
partner, and "I have children".

A state without any asset is valid: the inputs load and the forecast says that it
needs at least one asset. Values too large to calculate with give an error
message.

### Settings profiles

The navbar's **File** action opens a window that lets the user save the current
settings under a name (e.g. one per family member), then reload or delete any
saved profile. This supports planning for several people without separate
accounts. Names are normalized to a safe slug (`[a-z0-9_-]`), which also prevents
path traversal.

Storage goes through the `ProfileStore` abstraction so the backend is
swappable. The default `LocalDiskProfileStore` writes one JSON file per profile
under `.cache/finev/profiles/` (override the directory with
`WEALTH_APP_PROFILES_DIR`); the saved payload is the same snapshot used by the
autosave cache (`assets`/`profile`/`withdrawal`, plus the `language`
preference). Loading a profile repopulates the inputs and re-runs the forecast
(the active language is taken from the autosave cache, not changed on profile
load). A damaged profile is rejected as a whole: an error names the problem, the
current inputs stay as they are and autosave goes on. A future S3/database
backend only needs to implement `list_profiles` / `save_profile` /
`load_profile` / `delete_profile`.

## Requirements

- **SAVE-01** The user can save the current settings as a named profile, list saved
  profiles, load one back into the UI, and delete one. A damaged profile is rejected
  with an error and changes no input. Profiles are persisted through the swappable
  `ProfileStore` abstraction (local disk by default); names are normalized to a safe
  slug.
- **SAVE-02** Saving a named profile persists the current snapshot and lists it; loading
  it restores the inputs and re-runs; deleting it removes it. Profile names are
  slugified (rejecting empty names and neutralizing path traversal), and the local
  backend round-trips the stored state.
- **SAVE-03** States and profiles from before the tax calculation load: removed tax rates and
  their scenario values are dropped, a net part-time income becomes a gross one exactly once,
  and the missing inputs get their defaults.
