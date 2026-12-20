"""Check that every requirement in ``docs/specs`` has a test or is listed.

A test names the requirements it checks with ``@pytest.mark.spec("TAX-01")``.
The markers are read from the source of the tests, without running them. So a
marker also counts on a test that pytest skips or never collects, such as one
nested in a function or replaced by a later test of the same name.
Requirements without a test stand in ``docs/specs/untested.md``.
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

SPEC_DIR = Path("docs/specs")
INDEX_FILE = "README.md"
TEST_FILES = ("test_*.py", "*_test.py")
UNTESTED_FILE = "untested.md"
REQUIREMENTS_HEADING = "## Requirements"
UNTESTED_HEADING = "## Requirements without a test"

_INDEX_ROW = re.compile(r"\| \[[^\]]+\]\(([^)/#]+\.md)\) \| `([A-Z]+)` \|")
_BOLD_ID = re.compile(r"\*\*([A-Z]+-\d+)\b")
_ENTRY = re.compile(r"- \*\*([A-Z]+-\d{2,})\*\* \S")


@dataclass(frozen=True)
class Reference:
    """A requirement ID and the place where it stands.

    Attributes:
        spec_id: Requirement ID, such as ``TAX-01``.
        file: Path of the file, relative to the repository root.
        line: Line number, counted from 1.
    """

    spec_id: str
    file: str
    line: int

    @property
    def place(self) -> str:
        """Return the place as ``file:line``."""
        return f"{self.file}:{self.line}"


@dataclass(frozen=True)
class Parsed:
    """What was read from one or more files.

    Attributes:
        references: The requirement IDs that were found.
        problems: Messages about text that could not be read as an ID.
    """

    references: tuple[Reference, ...] = ()
    problems: tuple[str, ...] = ()


def merge(parts: Iterable[Parsed]) -> Parsed:
    """Join the results of several files into one."""
    collected = list(parts)
    return Parsed(
        tuple(ref for part in collected for ref in part.references),
        tuple(text for part in collected for text in part.problems),
    )


def parse_index(text: str) -> dict[str, str]:
    """Return the ID prefix of each spec file named in the index table."""
    return {
        match[1]: match[2]
        for line in text.splitlines()
        if (match := _INDEX_ROW.match(line))
    }


def parse_entries(text: str, file: str, heading: str) -> Parsed:
    """Return the IDs of the list items under a heading.

    Args:
        text: Markdown text.
        file: Path to name in messages.
        heading: The full heading line that starts the section.

    Returns:
        The IDs, and a problem for each item without a readable ID and text.
    """
    references: list[Reference] = []
    problems: list[str] = []
    inside = False
    for number, line in enumerate(text.splitlines(), start=1):
        if line.startswith("## "):
            inside = line.rstrip() == heading
        elif inside and line.startswith(("- ", "* ")):
            if match := _ENTRY.match(line):
                references.append(Reference(match[1], file, number))
            else:
                problems.append(
                    f"{file}:{number}: list item is not written as "
                    "'- **TAX-01** text'"
                )
    return Parsed(tuple(references), tuple(problems))


def parse_spec(text: str, file: str) -> Parsed:
    """Return the requirements of an area spec.

    Args:
        text: Markdown text of the spec.
        file: Path to name in messages.

    Returns:
        The IDs, and a problem for a spec without a requirement and for each
        bold ID that does not start an item under the requirements heading.
    """
    parsed = parse_entries(text, file, REQUIREMENTS_HEADING)
    problems = list(parsed.problems)
    if not parsed.references:
        problems.append(
            f"{file}: no requirement found under '{REQUIREMENTS_HEADING}'"
        )
    read = {(ref.line, ref.spec_id) for ref in parsed.references}
    problems += [
        f"{file}:{number}: {spec_id} is in bold but was not read as a "
        f"requirement. Write it as '- **{spec_id}** text' under "
        f"'{REQUIREMENTS_HEADING}', or without bold type to refer to it"
        for number, line in enumerate(text.splitlines(), start=1)
        for spec_id in _BOLD_ID.findall(line)
        if (number, spec_id) not in read
    ]
    return Parsed(parsed.references, tuple(problems))


def _is_spec_mark(node: ast.AST) -> bool:
    """Return whether a node is ``pytest.mark.spec`` or ``mark.spec``."""
    if not (isinstance(node, ast.Attribute) and node.attr == "spec"):
        return False
    owner = node.value
    return (isinstance(owner, ast.Attribute) and owner.attr == "mark") or (
        isinstance(owner, ast.Name) and owner.id == "mark"
    )


def _misplaced_marks(tree: ast.Module) -> Iterator[ast.AST]:
    """Yield the spec marks on functions and classes pytest does not collect."""
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            collected = node.name.startswith("test")
        elif isinstance(node, ast.ClassDef):
            collected = node.name.startswith("Test")
        else:
            continue
        if not collected:
            for decorator in node.decorator_list:
                yield from filter(_is_spec_mark, ast.walk(decorator))


def parse_markers(source: str, file: str) -> Parsed:
    """Return the IDs in the ``spec`` markers of a test file.

    Args:
        source: Python source of the test file.
        file: Path to name in messages.

    Returns:
        The IDs, and a problem for each marker that names no ID, names one
        in another way than as a string, or is not on a test.
    """
    tree = ast.parse(source, filename=file)
    calls = {
        id(node.func): node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
    }
    misplaced = {id(mark) for mark in _misplaced_marks(tree)}
    references: list[Reference] = []
    problems: list[str] = []
    for mark in ast.walk(tree):
        if not (isinstance(mark, ast.Attribute) and _is_spec_mark(mark)):
            continue
        place = f"{file}:{mark.lineno}"
        call = calls.get(id(mark))
        if id(mark) in misplaced:
            problems.append(f"{place}: spec marker is not on a test")
        elif call is None or not call.args or call.keywords:
            problems.append(
                f"{place}: spec marker needs at least one ID, "
                'such as spec("TAX-01")'
            )
        else:
            for arg in call.args:
                if isinstance(arg, ast.Constant) and isinstance(
                    arg.value, str
                ):
                    references.append(Reference(arg.value, file, arg.lineno))
                else:
                    problems.append(
                        f"{place}: spec marker takes plain strings only, "
                        f"not {ast.unparse(arg)}"
                    )
    return Parsed(tuple(references), tuple(problems))


def definition_problems(
    definitions: Sequence[Reference],
    index: Mapping[str, str],
    spec_files: Iterable[str],
) -> list[str]:
    """Check the requirement IDs themselves.

    Args:
        definitions: The requirements in the specs.
        index: ID prefix of each spec file, from the index table.
        spec_files: Names of the spec files that exist.

    Returns:
        A message per spec that is missing in the index or on disk, per ID
        with a prefix of another file and per ID that is defined twice.
    """
    names = set(spec_files)
    index_file = f"{SPEC_DIR}/{INDEX_FILE}"
    problems = [
        f"{SPEC_DIR}/{name}: spec is missing in the table of {index_file}"
        for name in sorted(names - index.keys())
    ]
    problems += [
        f"{index_file}: the table names {name}, which does not exist"
        for name in sorted(index.keys() - names)
    ]
    for ref in definitions:
        prefix = index.get(Path(ref.file).name)
        if prefix is not None and ref.spec_id.rsplit("-", 1)[0] != prefix:
            problems.append(
                f"{ref.place}: {ref.spec_id} does not have the prefix "
                f"{prefix} of this file"
            )
    return [*problems, *duplicate_problems(definitions)]


def duplicate_problems(references: Iterable[Reference]) -> list[str]:
    """Return a message per ID that stands in more than one place."""
    first: dict[str, Reference] = {}
    problems: list[str] = []
    for ref in references:
        earlier = first.setdefault(ref.spec_id, ref)
        if earlier is not ref:
            problems.append(
                f"{ref.place}: {ref.spec_id} is already in {earlier.place}"
            )
    return problems


def coverage_problems(
    definitions: Iterable[Reference],
    marked: Iterable[Reference],
    untested: Iterable[Reference],
) -> list[str]:
    """Compare the requirements with the tests and the list.

    Args:
        definitions: The requirements in the specs.
        marked: The IDs in the markers of the tests.
        untested: The IDs on the list of requirements without a test.

    Returns:
        A message per unknown ID, per requirement that has neither a test
        nor a place on the list, and per listed requirement with a test.
    """
    defined = {ref.spec_id: ref for ref in definitions}
    tests = {ref.spec_id: ref for ref in marked}
    listed = {ref.spec_id: ref for ref in untested}
    problems = [
        f"{ref.place}: {ref.spec_id} is not a requirement in {SPEC_DIR}"
        for ref in (*marked, *untested)
        if ref.spec_id not in defined
    ]
    problems += [
        f'{ref.place}: {spec_id} has no test. Mark one with spec("{spec_id}")'
        for spec_id, ref in defined.items()
        if spec_id not in tests and spec_id not in listed
    ]
    problems += [
        f"{ref.place}: {spec_id} has a test now ({tests[spec_id].place}). "
        "Remove it from the list"
        for spec_id, ref in listed.items()
        if spec_id in defined and spec_id in tests
    ]
    return problems


def check(root: Path) -> tuple[list[str], str]:
    """Run all checks on a repository.

    Args:
        root: Root folder of the repository.

    Returns:
        The problems found, and a one-line summary of the counts.
    """
    folder = root / SPEC_DIR
    names = sorted(
        path.name
        for path in folder.glob("*.md")
        if path.name not in (INDEX_FILE, UNTESTED_FILE)
    )
    index = parse_index((folder / INDEX_FILE).read_text(encoding="utf-8"))
    specs = merge(
        parse_spec(
            (folder / name).read_text(encoding="utf-8"), f"{SPEC_DIR}/{name}"
        )
        for name in names
    )
    untested = parse_entries(
        (folder / UNTESTED_FILE).read_text(encoding="utf-8"),
        f"{SPEC_DIR}/{UNTESTED_FILE}",
        UNTESTED_HEADING,
    )
    markers = merge(
        parse_markers(
            path.read_text(encoding="utf-8"),
            path.relative_to(root).as_posix(),
        )
        for path in sorted(
            path
            for pattern in TEST_FILES
            for path in (root / "tests").rglob(pattern)
        )
    )
    problems = [
        *specs.problems,
        *untested.problems,
        *markers.problems,
        *duplicate_problems(untested.references),
        *definition_problems(specs.references, index, names),
        *coverage_problems(
            specs.references, markers.references, untested.references
        ),
    ]
    defined = {ref.spec_id for ref in specs.references}
    listed = {ref.spec_id for ref in untested.references}
    tested = defined & {ref.spec_id for ref in markers.references}
    summary = (
        f"{len(defined)} requirements: {len(tested)} with a test, "
        f"{len(listed)} on the list in "
        f"{SPEC_DIR}/{UNTESTED_FILE}"
    )
    return problems, summary


def main() -> int:
    """Check this repository and return the exit code."""
    problems, summary = check(Path(__file__).resolve().parents[1])
    for problem in problems:
        print(problem, file=sys.stderr)
    print(summary)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
