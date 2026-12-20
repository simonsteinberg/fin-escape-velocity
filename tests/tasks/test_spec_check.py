"""Tests for the check that links requirements to tests."""

from __future__ import annotations

from pathlib import Path

import pytest
import spec_check

INDEX = """# Area specs

| Spec | ID prefix | Subject |
|---|---|---|
| [Fees](fees.md) | `FEE` | Fees. |
| [Dues](dues.md) | `DUE` | Dues. |

| Old ID | New ID | Spec |
|---|---|---|
| FR1 | FEE-01 | [fees.md](fees.md#requirements) |
"""
FEES = """# Fees

- FEE-99 stands outside the section.

## Requirements

- **FEE-01** First rule,
  see DUE-01.
- **FEE-02** Second rule.

## Notes

- A plain item.
"""
DUES = "## Requirements\n\n- **DUE-01** A rule.\n"
UNTESTED = "## Requirements without a test\n\n- **FEE-02** No test yet.\n"
TESTS = """import pytest

@pytest.mark.spec("FEE-01", "DUE-01")
def test_fee():
    pass
"""


def _repo(root: Path, **changed: str) -> Path:
    """Write a small repository that passes, with some files replaced."""
    files = {
        "index": ("docs/specs/README.md", INDEX),
        "fees": ("docs/specs/fees.md", FEES),
        "dues": ("docs/specs/dues.md", DUES),
        "untested": ("docs/specs/untested.md", UNTESTED),
        "tests": ("tests/sub/test_fees.py", TESTS),
    }
    for key, (name, text) in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(changed.get(key, text), encoding="utf-8")
    return root


def test_a_complete_repository_passes(tmp_path: Path) -> None:
    problems, summary = spec_check.check(_repo(tmp_path))

    assert problems == []
    assert summary.startswith("3 requirements: 2 with a test, 1 on the list")


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        pytest.param(
            {"tests": TESTS.replace('"DUE-01"', '"DUE-01", "FEE-07"')},
            "tests/sub/test_fees.py:3: FEE-07 is not a requirement",
            id="unknown ID in a test",
        ),
        pytest.param(
            {"dues": DUES + "- **DUE-02** New.\n"},
            "docs/specs/dues.md:4: DUE-02 has no test",
            id="new requirement without a test",
        ),
        pytest.param(
            {"untested": UNTESTED + "- **FEE-01** Old.\n"},
            "docs/specs/untested.md:4: FEE-01 has a test now "
            "(tests/sub/test_fees.py:3)",
            id="listed requirement with a test",
        ),
        pytest.param(
            {"untested": UNTESTED + "- **FEE-03** Gone.\n"},
            "docs/specs/untested.md:4: FEE-03 is not a requirement",
            id="listed ID that no longer exists",
        ),
        pytest.param(
            {"dues": DUES + "- **DUE-01** Again.\n"},
            "docs/specs/dues.md:4: DUE-01 is already in docs/specs/dues.md:3",
            id="ID defined twice",
        ),
        pytest.param(
            {"fees": FEES.replace("**FEE-01**", "**DUE-01**")},
            "docs/specs/fees.md:7: DUE-01 does not have the prefix FEE",
            id="prefix of another file",
        ),
        pytest.param(
            {
                "index": INDEX.replace(
                    "| [Dues](dues.md) | `DUE` | Dues. |", ""
                )
            },
            "docs/specs/dues.md: spec is missing in the table",
            id="spec missing in the index",
        ),
        pytest.param(
            {"index": INDEX.replace("dues.md", "rent.md")},
            "the table names rent.md, which does not exist",
            id="index names a missing spec",
        ),
        pytest.param(
            {"dues": DUES + "- DUE-02 without bold type.\n"},
            "docs/specs/dues.md:4: list item is not written as",
            id="requirement that cannot be read",
        ),
        pytest.param(
            {"dues": DUES.replace("## R", "### R")},
            "docs/specs/dues.md: no requirement found under",
            id="spec without requirements",
        ),
        pytest.param(
            {"dues": DUES + "\n**DUE-02** A paragraph.\n"},
            "docs/specs/dues.md:5: DUE-02 is in bold but was not read",
            id="requirement that is not a list item",
        ),
        pytest.param(
            {"dues": DUES + "  - **DUE-02** An indented item.\n"},
            "docs/specs/dues.md:4: DUE-02 is in bold but was not read",
            id="requirement in a nested list",
        ),
        pytest.param(
            {"dues": DUES + "\n## Notes\n\n- **DUE-02** Elsewhere.\n"},
            "docs/specs/dues.md:7: DUE-02 is in bold but was not read",
            id="requirement under another heading",
        ),
        pytest.param(
            {"untested": UNTESTED + "- **FEE-02** Again.\n"},
            "docs/specs/untested.md:4: FEE-02 is already in "
            "docs/specs/untested.md:3",
            id="ID listed twice",
        ),
        pytest.param(
            {"untested": UNTESTED + "- **FEE-01**\n"},
            "docs/specs/untested.md:4: list item is not written as",
            id="list entry without a subject",
        ),
        pytest.param(
            {"tests": TESTS + "\n@pytest.mark.spec\ndef test_b(): ...\n"},
            "tests/sub/test_fees.py:7: spec marker needs at least one ID",
            id="malformed marker",
        ),
    ],
)
def test_a_problem_names_file_and_id(
    tmp_path: Path, changed: dict[str, str], expected: str
) -> None:
    problems, _ = spec_check.check(_repo(tmp_path, **changed))

    assert any(expected in problem for problem in problems), problems


@pytest.mark.parametrize(
    "source",
    [
        '@pytest.mark.spec("A-01", "A-02")\ndef test_a(): ...',
        '@pytest.mark.spec("A-01")\n@pytest.mark.spec("A-02")\n'
        "async def test_a(): ...",
        '@mark.spec("A-01")\nclass TestA:\n'
        '    @mark.spec("A-02")\n    def test_a(self): ...',
        'pytestmark = [pytest.mark.e2e, pytest.mark.spec("A-01", "A-02")]',
        '@pytest.mark.parametrize("x", [\n'
        '    pytest.param(1, marks=pytest.mark.spec("A-01")),\n'
        '    pytest.param(2, marks=pytest.mark.spec("A-02")),\n'
        "])\ndef test_a(x): ...",
    ],
    ids=["one marker", "two markers", "class", "module", "param"],
)
def test_markers_are_found_wherever_pytest_allows_them(source: str) -> None:
    parsed = spec_check.parse_markers(source, "test_a.py")

    assert sorted(ref.spec_id for ref in parsed.references) == ["A-01", "A-02"]
    assert parsed.problems == ()


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("@pytest.mark.spec\ndef test_a(): ...", "at least one ID"),
        ("@pytest.mark.spec()\ndef test_a(): ...", "at least one ID"),
        ('@pytest.mark.spec(id="A-01")\ndef test_a(): ...', "at least one ID"),
        ("@pytest.mark.spec(A)\ndef test_a(): ...", "plain strings only"),
        ("@pytest.mark.spec(1)\ndef test_a(): ...", "plain strings only"),
        ('@pytest.mark.spec("A-01")\ndef helper(): ...', "not on a test"),
        ('@pytest.mark.spec("A-01")\nclass Helper: ...', "not on a test"),
    ],
)
def test_malformed_markers_are_reported(source: str, expected: str) -> None:
    parsed = spec_check.parse_markers(source, "test_a.py")

    assert parsed.references == ()
    assert len(parsed.problems) == 1
    assert parsed.problems[0].startswith("test_a.py:1: ")
    assert expected in parsed.problems[0]


def test_both_names_of_test_files_are_read(tmp_path: Path) -> None:
    repo = _repo(tmp_path, untested="", tests=TESTS)
    (repo / "tests/fees_test.py").write_text(
        TESTS.replace('"DUE-01"', '"FEE-02"'), encoding="utf-8"
    )

    problems, summary = spec_check.check(repo)

    assert problems == []
    assert summary.startswith("3 requirements: 3 with a test, 0 on the list")


def test_a_comment_or_a_string_is_not_a_marker() -> None:
    source = '# @pytest.mark.spec("A-01")\nTEXT = \'pytest.mark.spec("A-01")\''

    assert spec_check.parse_markers(source, "test_a.py") == spec_check.Parsed()


def test_main_prints_the_problems_and_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = _repo(tmp_path, dues=DUES + "- **DUE-02** New.\n")
    monkeypatch.setattr(
        spec_check, "__file__", str(repo / ".tasks" / "spec_check.py")
    )

    assert spec_check.main() == 1
    assert "DUE-02 has no test" in capsys.readouterr().err

    _repo(tmp_path)
    assert spec_check.main() == 0
