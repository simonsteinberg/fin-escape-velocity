# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> **Design and requirements:** see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for
> the system design and [docs/specs/](docs/specs/README.md) for what the system does
> and the requirements it satisfies, one file per area. They are the canonical
> spec: **keep them current** (see [Keeping the specs current](#keeping-the-specs-current)).

## What this project is

A German personal-finance forecasting tool: a NiceGUI web app (and CLI) that projects wealth over time, accounting for ETF gains, bAV (occupational pension) transfers/payouts, DRV state pension, inheritance (Erbschaftsteuer), and German-specific taxation (Abgeltungssteuer + Soli).

## Project layout

- Application/business logic: `src/finev/`
- Agentic projects (isolated): `.agents/<subproject>/` — each with its own `pyproject.toml`, `mise.toml`, and `src/` tree
- Tests: `tests/finev/`; tests for the repository tooling in `.tasks/`: `tests/tasks/`
- Docs: `docs/ARCHITECTURE.md` (overview, modules, engine), `docs/specs/` (rules and
  requirements per area, with an index of areas and IDs), `docs/changes/` (one short
  change spec per feature), `docs/templates/` (templates for both)
- Project metadata and tool config: `pyproject.toml`, `mise.toml`

## Architecture

The domain flows in one direction: **models → config/forecast/pension → UI/CLI**.
Business logic stays in the pure engine modules; `ui.py`/`cli.py`/`app.py` are
presentation only and must not contain domain math. The pure helper modules
(`ui_state`, `ui_view`, `i18n`, `profile_store`) carry no NiceGUI dependency so
they stay unit-testable without rendering a page.

| Module | Role |
|--------|------|
| `models.py` | Domain types: `UserProfile`, `Asset`, `StatePension`, `WithdrawalPlan`; enums for `AssetType` (ETF/bAV/Cash/Inheritance/VBLklassik/Investment/Altersvorsorgedepot/Part-time income), `BAVStrategy`, `DepotPayoutOption`, `AllocationStrategy`, `InheritanceRelationship`, `InvestmentKind`, `FilingStatus` |
| `config.py` | Loads and validates `config.json` — static German tax parameters (Abgeltungssteuer, Soli, Erbschaftsteuer brackets by heir class, DRV constants, income tax tariff, social insurance rates) |
| `forecast.py` | Core calculation engine — deterministic monthly projection using the above models; returns a pandas DataFrame |
| `uncertainty.py` | Pure worst/best case range of the total: reruns the forecast at the ends of the user's rate bounds |
| `retirement.py` | Pure search for the earliest retirement age and the highest withdrawal without borrowing for living costs; a generator that pauses after every engine run |
| `pension.py` | Pure DRV state-pension estimate helpers (display-only figures); no I/O, no UI |
| `altersvorsorge.py` | Pure Altersvorsorgedepot rules (allowances, tax refund, payout instalment, taxable part of a payout); sources in `docs/sources/altersvorsorgedepot.md` |
| `income_tax.py` | Pure income tax rules (tariff, splitting, solidarity surcharge, taxable income); not used by the forecast yet; sources in `docs/sources/income-tax.md` |
| `social_insurance.py` | Pure social contributions of employees and pensioners; not used by the forecast yet |
| `net_pay.py` | Pure net pay of a job and its inverse, net to gross; not used by the forecast yet |
| `ui_state.py` | Pure UI state: defaults, JSON persistence, coercion, row normalization, and row→`Asset` conversion; no NiceGUI dependency |
| `ui_view.py` | Pure UI presentation helpers: currency formatting, chart options, yearly display frame, loaders for the bundled `static/` files; no NiceGUI dependency |
| `static/` | Browser assets: `favicon.svg`, `theme.css` (design tokens, page frame, widget styles; colors go in its token blocks only) and `frame.js` (section rail, chart colors) |
| `i18n.py` | Pure translation catalog and lookup helpers (English default, German); `make_translator` resolves the active language to a translator callable. Lookups fall back to English then the raw key; no NiceGUI dependency |
| `profile_store.py` | Named settings-profile storage behind a pluggable `ProfileStore` ABC (`LocalDiskProfileStore` persists each profile as JSON); layered on top of the single autosaved working state in `ui_state` |
| `ui_config.py` | Loads and validates `ui_config.json` — presentation-only UI settings (layout max width, color scheme); maps the scheme to NiceGUI's dark-mode value and the width to a CSS declaration, plus the navbar toggle's cycle/icon helpers; no NiceGUI dependency |
| `ui.py` | NiceGUI page: the `_WealthPage` controller class holds widget refs + state and binds event handlers as methods (unit-testable); `build_wealth_page()` is the thin entry point. Delegates all logic to the engine and `ui_state`/`ui_view` |
| `app.py` | NiceGUI server launcher on `127.0.0.1`; auto-selects a free port in 8081–8130 and opens the browser; respects the `WEALTH_APP_PORT` and `WEALTH_APP_OPEN_BROWSER` (`0`: do not open) env vars |
| `cli.py` | Console entry point: builds a default scenario and prints yearly totals |
| `greet.py` | Tiny version entry point (`finev-version` script); `get_version()` is the runtime version source read from installed package metadata |

`config.json` is the authoritative source for all German tax constants. When tax rules change, update it — not the Python code.

## Keeping the specs current

The area specs in [docs/specs/](docs/specs/README.md) and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) are the canonical description of what
the system does and the requirements it satisfies. Treat them as part of the
deliverable, not as after-the-fact documentation:

- When a change in a session alters something they cover — behaviour, a
  forecast/tax rule, a model or enum, the module architecture, a default, an
  input/output, a configuration key, or a functional requirement / acceptance
  criterion — **update the area spec (or `ARCHITECTURE.md`) in the same
  change**, so it never drifts from the code.
- Update them proactively when you judge it relevant; you do not need to be asked.
- A pull request that changes design- or requirement-relevant behaviour without
  updating these files is incomplete.
- Keep edits scoped: change the sections the work actually affects, and keep the
  docs consistent with `config.json`, `models.py`, and the engine.
- If a change makes a requirement obsolete, remove or amend it rather than leaving
  a stale entry.

## Spec-driven changes

A new feature or a change in behaviour starts with a spec, not with code:

1. Write a change spec in `docs/changes/` from the
   [template](docs/templates/change.md).
2. For a new feature, wait until the user has approved the change spec before
   writing code.
3. Derive the tests from the requirements and mark each one with the IDs it checks:
   `@pytest.mark.spec("TAX-01")`. Mark a test only if it would fail when the
   requirement is broken.
4. Update the area spec in the same pull request.
5. The reviewer checks the pull request against its requirement IDs.

Bug fixes, dependency updates and small styling changes need no change spec. A bug
fix still updates the area spec if its text was wrong or incomplete.

`mise run spec-check` fails when a requirement has no test. Requirements that were
already untested when the check was added are listed in
[docs/specs/untested.md](docs/specs/untested.md). Never add an entry there.

## Git worktrees

When asked to work in a git worktree, create it under `.worktree/<worktree-name>`.

## Python and tooling

- Python 3.15.2
- Dependency management via `mise run sync` (uv)
- Use `mise` tasks for all common operations:

| Task | Purpose |
|------|---------|
| `mise run sync` | Install / update dependencies |
| `mise run install-browsers` | Download the Playwright Chromium browser for browser-based tests/verification |
| `mise run format` | Auto-format code |
| `mise run format-check` | Check formatting without modifying files (CI gate) |
| `mise run lint` | Run linter |
| `mise run typecheck` | Run mypy static type checks (CI gate) |
| `mise run spec-check` | Check that every requirement in `docs/specs/` has a test or is listed as untested (CI gate) |
| `mise run check` | Run format-check + lint + typecheck + spec-check + tests together |
| `mise run test` | Run full test suite |
| `mise run test-e2e` | Run only the end-to-end tests that launch the CLI/app entry points |
| `mise run coverage` | Run tests with coverage report |
| `mise run coverage-ci` | Run tests producing JUnit XML + HTML/XML coverage artifacts (CI) |
| `mise run app` | Start the NiceGUI web app and open it in the browser (set `WEALTH_APP_OPEN_BROWSER=0` in automated runs) |
| `mise run run` | Run the CLI forecast |
| `mise run kill` | Kill any running app instance |
| `mise run version` | Print the current project version |
| `mise run changelog-check` | Fail if `CHANGELOG.md` `[Unreleased]` is empty |
| `mise run release -- {patch\|minor\|major}` | Bump version, roll changelog, commit, tag, push |
| `mise run setup-repo` | Rename the project from `finev` to a chosen name |
| `mise run branch-clean-up` | Delete all local/remote branches except `main`, `develop`, and the current one |

Run a single test file or test:
```bash
mise run test -- tests/finev/test_forecast.py
mise run test -- tests/finev/test_forecast.py::test_name
```

Coverage minimum is **58%** (enforced in CI).

- Add a unique `mise` task for every new runnable workflow: `mise run workflow-<slug>`

## General principles

- Make minimal, targeted edits; do not disturb unrelated code
- Good code is easy to change; all AI-authored code should stay easy to change as requirements evolve
- Keep public APIs stable unless a change is explicitly requested
- Apply separation of concerns — keep orchestration, reasoning, and side effects distinct (see WAT below)
- Fail loudly: do not swallow errors or hide failures
- Leave touched code clearer or safer than you found it, within the task scope

## Empiricism over speculation

- Treat software development as an empirical discipline: measure, observe, adjust — do not guess and proceed
- When facing a design decision or a performance question, prefer a small focused experiment over a confident assumption
- If you cannot measure whether a change improved things, treat the change as unverified — find a way to make it observable before committing to it
- This applies to agentic work especially: a hypothesis about prompt behavior or tool performance is only valid after evaluation, not before

## Design

### Modularity

- Design every module, class, and tool for high cohesion and low coupling — each unit should do one thing well and depend on as few others as possible
- A component is well-designed if it can be understood, tested, and replaced in isolation without understanding the rest of the system
- Avoid deep dependency chains; if a change in one module ripples unexpectedly through others, treat that as a design problem to fix, not a fact to work around
- Keep modules small enough that their entire purpose is obvious from a brief read

### Abstractions

- Introduce an abstraction only when it removes genuine duplication or hides a complexity that callers should not need to know about
- A leaky or premature abstraction is worse than no abstraction — it adds indirection without reducing complexity
- If an abstraction is hard to name clearly, it is probably the wrong boundary; reconsider the split
- When removing or collapsing an abstraction makes the code clearer, do it — more layers are not inherently better

### Testability as a design signal

- If something is hard to test, that is a design problem, not a testing problem — fix the design
- Hard-to-test code is typically a symptom of tight coupling, hidden state, or mixed concerns; use the difficulty as a diagnostic
- Design modules and tools so their behavior can be verified without running the full system; if you need the whole stack to test one function, the boundaries are wrong

## Code style

- Use type hints throughout: function signatures, public APIs, and meaningful internal variables
- Prefer concrete types; use `Optional`/`Union` explicitly rather than implicitly
- Write Google-style docstrings for every public function, method, and class
- Prefer clarity over cleverness — choose the simplest correct solution
- Comment only when logic is non-obvious; document intent, not mechanics

## Testing

These rules apply to correctness tests (unit, integration, replay). For benchmarking and optimization loops, see the next section.

- Use `pytest` (not `unittest`)
- Always implement tests for new code; do not merge new functionality without coverage unless explicitly waived.
- Tests live in `tests/finev/`; mirror the source tree for unit tests
- Follow TDD (red-green-refactor) for new functionality:
  1. Write failing tests first
  2. Implement the minimum code to pass
  3. Refactor while keeping tests green
- Keep tests small, focused on behavior, and free of unnecessary duplication
- Cover: expected behavior, edge cases, and regressions

## Eval-improvement loop (benchmarking and optimization)

When improving code quality, performance, or model behavior, run a structured improvement loop rather than making ad-hoc changes.

**Loop structure**
1. **Baseline** — run the benchmark or eval suite and record the current score/metric
2. **Hypothesize** — identify the most likely lever for improvement based on the results
3. **Change** — make one focused change (prompt, logic, model, config, etc.)
4. **Evaluate** — re-run the benchmark and compare against the previous score
5. **Decide** — continue if there is meaningful improvement; stop if the exit condition is met

**Exit conditions — stop the loop when any of the following is true**
- The target metric or goal has been reached
- The last N consecutive cycles produced improvement below the minimum threshold (default: N=3 cycles, threshold=1%)
- A hard cycle cap is reached (default: 10 cycles) — log a summary and stop rather than running indefinitely

**Rules**
- Make only one change per cycle so causality is clear; do not bundle multiple changes
- Record every cycle: what changed, what the score was before and after, and why the change was made
- If a change makes things worse, revert it before the next cycle
- If the loop exits without reaching the goal, summarize what was tried, what the ceiling appears to be, and what the next logical avenue would be
- Never silently exit the loop — always emit a final summary with the trajectory of scores

## Pre-commit checklist

Work in two loops before committing:

**Loop 1 — formatting, lint, types, and spec links (repeat until clean)**
```
mise run format && mise run lint && mise run typecheck && mise run spec-check
```
Fix all reported issues, then re-run. Repeat until all pass with no warnings or errors.

**Loop 2 — tests (repeat until green)**
```
mise run test
```
Fix all failures, then re-run. Repeat until the full suite passes.

(`mise run check` runs format-check + lint + typecheck + spec-check + tests in one go — the same gates as CI.)

Do not move from loop 1 to loop 2 while lint, types or the spec check are still failing. Do not commit while any test is failing.

Commit message format: `<type>(<scope>): <concise description of what and why>`

Types: `feat` | `fix` | `chore` | `docs` | `refactor` | `test` | `ci`

Example: `feat(finev): add retry backoff to espresso tool`

## Pull request workflow

- Start from an up-to-date `main` and create a short-lived branch.
- Make the smallest change that fully solves the task.
- Complete the pre-commit checklist (format, lint, types, spec check, tests).
- Commit with the required message format.
- Open a PR with a clear summary and explicit testing notes.
- Do not merge until CI is green and any required reviews are complete.
- Merge and delete the branch; sync `main`.

## Versioning and releases

The project uses **Semantic Versioning** (`MAJOR.MINOR.PATCH`). See
[docs/VERSIONING.md](docs/VERSIONING.md) for the full rationale, the GitHub
Release flow, and how to retire a vulnerable version. Operational rules:

- The canonical version lives in `pyproject.toml`. **Never hand-edit it** — change
  it only via `uv version --bump …` (driven by `mise run release`). Runtime reads
  it through `finev.greet.get_version()`; the web UI shows it via
  `ui_view.version_label_text()`.
- Pre-1.0, breaking changes go in the `MINOR` slot, fixes in `PATCH`.
- Keep `CHANGELOG.md` (Keep a Changelog format) current: add bullets under
  `[Unreleased]` as you work. `mise run changelog-check` fails a release with an
  empty `[Unreleased]`.
- Cut a release with `mise run release -- {patch|minor|major}` from a clean,
  up-to-date `main`. It runs the gates, bumps the version, rolls the changelog,
  commits, tags `vX.Y.Z`, and pushes. The pushed tag triggers
  `.github/workflows/release.yml`, which verifies the tagged commit and publishes
  the GitHub Release.
- The baseline `v0.1.0` is published by tagging directly (see the doc); the
  `release` task is for every release after the baseline.

## Continuous integration discipline

- Integrate with the mainline branch frequently — at minimum daily, ideally every completed unit of work
- Keep branches short-lived; a branch that lives longer than a day is a liability accumulating merge risk
- `main` must remain releasable at all times — do not merge code that breaks the build, fails tests, or leaves a feature half-wired without a flag
- Use feature flags to merge incomplete work safely rather than keeping long-running branches
- If a change is too large to integrate safely in one go, break it into smaller steps that each leave the system in a valid state

## Deployability

- Every commit merged to `main` should be releasable — not necessarily released, but ready to be
- Incomplete features must be hidden behind a flag or left fully inactive, not left partially wired
- Treat a broken `main` as the highest priority fix; nothing else takes precedence until it is green

## Security and data handling

- Never commit secrets or credentials; use environment variables or a secret store
- Avoid logging sensitive data; redact or omit at ingestion boundaries
- Validate all external inputs with Pydantic models before use

## Agentic AI — WAT pattern

All agentic features follow the **WAT** separation strictly:

| Layer | Responsibility |
|-------|---------------|
| **W**orkflow | Orchestration and control flow only — no reasoning, no side effects |
| **A**gent | Reasoning and decision logic only — no direct I/O or tool calls outside the framework |
| **T**ool | Deterministic capabilities and side effects only — no reasoning |

**Prompts must not encode workflow routing, retries, or policy decisions.** Keep orchestration in the workflow layer.

Use **PydanticAI** for agent/model integration and structured outputs by default. If graph orchestration is needed, LangGraph may be used as the workflow engine while preserving WAT separation.

## Agentic AI — folder conventions

```
.agents/
  tools/        # standalone tool implementations and integrations
  workflows/    # standalone workflow orchestration and checkpoints
  agents/       # standalone agent definitions and prompts
  schemas/      # shared Pydantic models across agentic projects
  guardrails/   # safety policies, budgets, and validation
```

Each subdirectory under `.agents/` is an isolated Python project with its own `pyproject.toml`, `mise.toml`, and `src/` tree. Do **not** add agentic dependencies to the main `pyproject.toml`.

## Agentic AI — new workflow checklist

For every new workflow `<workflow_slug>`, create these docs before writing code:

| File | Contents |
|------|---------|
| `docs/workflows/<slug>/specification.md` | Problem statement, stakeholders, SHALL requirements, non-goals, acceptance criteria |
| `docs/workflows/<slug>/plan.md` | Scope, architecture and WAT mapping, milestones, test strategy, rollout |
| `docs/workflows/<slug>/README.md` | Purpose, inputs/outputs, architecture, running, configuration, testing, limitations |

If requirements are unclear, ask before implementing.

When modifying an existing workflow, update only that workflow's scoped docs.

## Agentic AI — determinism, safety, and robustness

**Determinism**
- Use typed Pydantic models for all workflow state
- Make workflow transitions explicit and replayable
- Use stable serialization and hashable checkpoints for replay tests

**Safety**
- Enforce tool allowlists/denylists per environment
- Validate all tool inputs and outputs with Pydantic models
- Add timeouts, retries with bounded counts and exponential backoff

**Robustness**
- Fail closed on policy validation errors
- Treat tools as unreliable boundaries; handle transient failures explicitly
- Provide fallback paths and explicit error states — no silent failures

**Cost efficiency**
- Prefer cheaper models where output quality is acceptable; escalate deliberately
- Cache responses where deterministic and safe
- Track token/cost budgets in workflows and enforce hard caps
