# CLAUDE.md

Guidance for Claude Code in this repository.

## What this project is

A German personal-finance forecasting tool: a NiceGUI web app and CLI that projects
wealth over time (ETF gains, bAV, DRV state pension, inheritance, Abgeltungssteuer and
Soli). Rules and requirements are in [docs/specs/](docs/specs/README.md), one file per
area. The engine's step order and the limits of `spec-check` are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Layout

- `src/finev/`: application and business logic
- `tests/finev/`: tests, mirroring the source; `tests/tasks/`: tests of `.tasks/`
- `docs/specs/`: area specs; `docs/sources/`: legal sources; `docs/templates/spec.md`:
  template for a new area spec
- `.agents/<subproject>/`: isolated agentic projects (see the end of this file)

## Architecture

Data flows one way: **models → config/forecast/pension → UI/CLI**. `ui.py`, `cli.py`
and `app.py` are presentation only and must not contain domain math. The pure helpers
`ui_state`, `ui_scenario`, `ui_view`, `ui_cashflow`, `i18n`, `profile_store` and
`ui_config` have no NiceGUI dependency, so they are tested without rendering a page.

`config.json` is the source of all German tax constants: when a tax rule changes, edit
it, not the Python. `ui_config.json` is the source of the presentation settings. Colors
go only in the token blocks of `static/theme.css`.

### Modules

| Module | Role |
|--------|------|
| `models.py` | Domain types (`UserProfile`, `Asset`, `StatePension`, `WithdrawalPlan`) and enums |
| `config.py` | Loads and validates `config.json` |
| `forecast.py` | Engine: deterministic monthly projection, returns a DataFrame; `explain_forecast` adds the monthly cashflows |
| `cashflow.py` | Who pays for the living costs, and the yearly check of the total; only adds up what the engine books |
| `uncertainty.py` | Scenario of the total: reruns the forecast with the scenario values of the sliders |
| `retirement.py` | Earliest retirement age and highest withdrawal without borrowing; pauses after every engine run |
| `pension.py` | DRV state-pension estimates (display only) |
| `altersvorsorge.py` | Altersvorsorgedepot rules (sources in `docs/sources/altersvorsorgedepot.md`) |
| `income_tax.py` | Income tax and surcharge (sources in `docs/sources/income-tax.md`) |
| `social_insurance.py` | Social contributions of employees, pensioners and voluntary members |
| `tax_year.py` | Tax and contributions of one year of age, split over its months; called once a year by the engine |
| `net_pay.py` | Net pay of a job and its inverse; converts net amounts of old saved states |
| `ui_scenario.py` | Slider positions, limits and formatting of the scenario values; settles them after an edit |
| `ui_state.py` | UI defaults, JSON persistence, coercion, row to `Asset` conversion |
| `ui_view.py` | Currency formatting, chart options, yearly display frame, loaders for `static/` |
| `ui_cashflow.py` | Chart options and rows of the living costs and of the yearly check |
| `static/` | `favicon.svg`, `theme.css` (design tokens, widget styles), `frame.js` (section rail, chart colors) |
| `i18n.py` | Translation catalog (English default, German); lookups fall back to English, then the key |
| `profile_store.py` | Named settings profiles behind the `ProfileStore` ABC (`LocalDiskProfileStore`) |
| `ui_config.py` | Loads and validates `ui_config.json` (layout width, color scheme) |
| `ui.py` | NiceGUI page: `_WealthPage` controller; `build_wealth_page()` is the entry point |
| `app.py` | Server launcher on `127.0.0.1`: free port in 8081 to 8130 (or `WEALTH_APP_PORT`); opens the browser unless `WEALTH_APP_OPEN_BROWSER=0` |
| `cli.py` | Console entry point: default scenario, prints yearly totals |
| `greet.py` | `finev-version` script; `get_version()` reads the installed package metadata |

## Specs are canonical

The area specs and `ARCHITECTURE.md` describe what the system does. Update them in the
same change whenever behaviour, a rule, a default, an input or output, a model or enum,
a config key or the step order changes. Amend or remove a requirement that becomes
obsolete; never leave it stale. Keep them consistent with `config.json`, `models.py`
and the engine.

### Workflow for a feature or behaviour change

1. Edit the area spec first: rules, new requirements with new IDs (never reuse one), and
   a `## Decisions` line for each rejected option.
2. For a new feature, show the spec diff to the user and wait for approval before
   writing code.
3. Derive the tests from the requirements. Mark each with `@pytest.mark.spec("TAX-01")`,
   only if it would fail when the requirement is broken.
4. The PR description has a short summary of the change, the reason and the IDs. There
   is no separate change document. The reviewer checks the PR against the IDs.

Bug fixes, dependency updates and small styling changes need no spec first. A bug fix
still corrects a spec that was wrong or incomplete.

`mise run spec-check` fails when a requirement has no test. Never add an entry to
[docs/specs/untested.md](docs/specs/untested.md).

## Tooling

- Python 3.15.2. Run everything through `mise`; `mise tasks` lists all tasks.
- Worktrees go under `.worktree/<name>`.
- A new runnable workflow gets a task named `workflow-<slug>`.

| Task | Purpose |
|------|---------|
| `mise run sync` | Install dependencies (uv) |
| `mise run install-browsers` | Playwright Chromium for browser tests |
| `mise run format` / `lint` / `typecheck` / `spec-check` | Formatter, linter, mypy, spec check |
| `mise run test` | Full test suite |
| `mise run check` | format-check, lint, typecheck, spec-check and tests (the CI gates) |
| `mise run test-e2e` | End-to-end tests that launch the CLI and the app |
| `mise run app` / `run` / `kill` | Start the web app / run the CLI forecast / stop app instances |
| `mise run changelog-check` | Fail if `[Unreleased]` in `CHANGELOG.md` is empty |
| `mise run release -- {patch\|minor\|major}` | Release (see Versioning) |

Run one test: `mise run test -- tests/finev/test_forecast.py::test_name`.
Coverage minimum is 58% in CI (`mise run coverage`).

## Code and tests

- Make minimal, targeted edits. Keep public APIs stable unless a change is requested.
- Use type hints everywhere and Google-style docstrings on public functions, methods and
  classes. Comment only non-obvious logic.
- Fail loudly: do not swallow errors.
- Validate external inputs with Pydantic. Commit no secrets and log no sensitive data.
- Use `pytest`, not `unittest`. New code needs tests; write the failing test first.
- When a change is meant to improve performance or quality, measure before and after
  instead of guessing.
- Optimization loop: record a baseline; change one thing per cycle; record the score
  after each cycle; revert a change that makes it worse; stop when the goal is met, after
  3 cycles that improve by less than 1%, or after 10 cycles; always end with a summary of
  the scores.

## Before you commit

Run `mise run format && mise run lint && mise run typecheck && mise run spec-check`
until clean, then `mise run test` until green (`mise run check` runs all of it). Do not
commit while anything fails.

- Commit message: `<type>(<scope>): <what and why>` with type `feat`, `fix`, `chore`,
  `docs`, `refactor`, `test` or `ci`. Example: `feat(finev): add retry backoff to espresso tool`.
- Branch from an up-to-date `main`. Open a PR with a summary and testing notes. Merge
  only when CI is green and required reviews are done, then delete the branch.
- `main` must always be releasable. Hide unfinished features behind a flag.

## Versioning

Semantic Versioning; details in [docs/VERSIONING.md](docs/VERSIONING.md).

- Never hand-edit the version in `pyproject.toml`. Use `uv version --bump`, driven by
  `mise run release`.
- Before 1.0, breaking changes go in MINOR and fixes in PATCH.
- Keep `[Unreleased]` in `CHANGELOG.md` current as you work.
- Release from a clean, up-to-date `main` with `mise run release -- {patch|minor|major}`.

## Agentic work (`.agents/`)

For anything under `.agents/`, read
[.github/instructions/agentic-workflows.instructions.md](.github/instructions/agentic-workflows.instructions.md)
first (WAT pattern, determinism, safety, cost, docs per workflow). Each subproject is
isolated; add no agentic dependencies to the main `pyproject.toml`.
