"""Canonical study-plan loading and validation."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import cast

SCHEMA_VERSION: int = 1
PLAN_FILE: str = "plan.json"
SUBJECTS_FILE: str = "subjects.csv"
PREREQUISITES_FILE: str = "prerequisites.csv"
SUBJECT_COLUMNS: tuple[str, ...] = (
    "id",
    "name",
    "kind",
    "elective_group",
    "duration_terms",
)
PREREQUISITE_COLUMNS: tuple[str, ...] = ("subject_id", "prerequisite_id")
VALID_DURATION_UNITS: frozenset[str] = frozenset({"term"})
VALID_KINDS: frozenset[str] = frozenset({"mandatory", "elective"})
ID_PATTERN: re.Pattern[str] = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")


@dataclass(frozen=True, slots=True)
class ElectiveGroup:
    """Represent a group of elective subjects with a required count."""

    id: str
    choose: int


@dataclass(frozen=True, slots=True)
class Subject:
    """Represent one canonical subject in a study plan."""

    id: str
    name: str
    kind: str
    elective_group: str | None
    duration_terms: int


@dataclass(frozen=True, slots=True)
class StudyPlan:
    """Represent a validated canonical study plan."""

    schema_version: int
    plan_id: str
    name: str
    institution: str
    duration_unit: str
    elective_groups: tuple[ElectiveGroup, ...]
    subjects: tuple[Subject, ...]
    prerequisites: dict[str, tuple[str, ...]]


class PlanValidationError(ValueError):
    """Report a canonical study-plan validation failure."""

    def __init__(self, errors: list[str]) -> None:
        """Initialize the error with validation messages.

        Args:
            errors: Validation messages collected for the plan.
        """
        self.errors: tuple[str, ...] = tuple(errors)
        super().__init__("; ".join(self.errors))


def _is_nonempty_str(value: object) -> bool:
    """Return whether a value is a non-empty string.

    Args:
        value: Candidate metadata value.

    Returns:
        ``True`` when the value is a non-empty string.
    """
    return isinstance(value, str) and bool(value.strip())


def _is_plain_int(value: object) -> bool:
    """Return whether a value is an integer and not a boolean.

    Args:
        value: Candidate metadata value.

    Returns:
        ``True`` for non-boolean integers.
    """
    return isinstance(value, int) and not isinstance(value, bool)


def _read_csv(path: Path, errors: list[str]) -> list[tuple[int, list[str]]]:
    """Read a CSV file into numbered rows.

    Args:
        path: CSV file to read.
        errors: Output list of validation messages.

    Returns:
        Rows paired with their one-based line number.
    """
    if not path.is_file():
        errors.append(f"{path.name}:1: file not found")
        return []
    try:
        text: str = path.read_text(encoding="utf-8")
        parsed: list[list[str]] = list(csv.reader(text.splitlines()))
    except (OSError, csv.Error) as exc:
        errors.append(f"{path.name}:1: cannot read CSV: {exc}")
        return []
    rows: list[tuple[int, list[str]]] = []
    for index, row in enumerate(parsed, start=1):
        rows.append((index, row))
    return rows


def _parse_groups(
    metadata: dict[str, object],
    errors: list[str],
) -> list[ElectiveGroup]:
    """Validate and build the elective groups from plan metadata.

    Args:
        metadata: Parsed plan metadata object.
        errors: Output list of validation messages.

    Returns:
        Elective groups found in the metadata.
    """
    groups_value: object = metadata.get("elective_groups")
    if not isinstance(groups_value, list):
        errors.append("plan.json:1: elective_groups must be a list")
        return []
    groups: list[ElectiveGroup] = []
    seen_ids: set[str] = set()
    items: list[object] = cast(list[object], groups_value)
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"plan.json:1: elective_groups[{index}] must be an object")
            continue
        group_data: dict[str, object] = cast(dict[str, object], item)
        group_id_value: object = group_data.get("id")
        choose_value: object = group_data.get("choose")
        if not _is_nonempty_str(group_id_value):
            errors.append(f"plan.json:1: elective_groups[{index}].id must be a non-empty string")
            continue
        group_id: str = cast(str, group_id_value)
        if group_id in seen_ids:
            errors.append(f"plan.json:1: duplicate elective group id: {group_id}")
            continue
        if not _is_plain_int(choose_value) or cast(int, choose_value) < 1:
            errors.append(
                f"plan.json:1: elective group {group_id} choose must be a positive integer"
            )
            continue
        choose: int = cast(int, choose_value)
        seen_ids.add(group_id)
        groups.append(ElectiveGroup(id=group_id, choose=choose))
    return groups


def _parse_subjects(
    rows: list[tuple[int, list[str]]],
    group_ids: set[str],
    errors: list[str],
) -> tuple[list[Subject], set[str]]:
    """Validate subject CSV rows and build subjects.

    Args:
        rows: Numbered CSV rows from the subjects file.
        group_ids: Known elective group identifiers.
        errors: Output list of validation messages.

    Returns:
        Parsed subjects and the set of subject identifiers.
    """
    subjects: list[Subject] = []
    subject_ids: set[str] = set()
    if not rows:
        return subjects, subject_ids
    header_line: int = rows[0][0]
    header: list[str] = rows[0][1]
    if tuple(header) != SUBJECT_COLUMNS:
        errors.append(f"{SUBJECTS_FILE}:{header_line}: expected header {','.join(SUBJECT_COLUMNS)}")
        return subjects, subject_ids
    for line_number, row in rows[1:]:
        if not row or not any(cell.strip() for cell in row):
            continue
        if len(row) != len(SUBJECT_COLUMNS):
            errors.append(f"{SUBJECTS_FILE}:{line_number}: expected {len(SUBJECT_COLUMNS)} columns")
            continue
        subject_id: str = row[0].strip()
        name: str = row[1].strip()
        kind: str = row[2].strip()
        elective_group_raw: str = row[3].strip()
        duration_raw: str = row[4].strip()
        if not ID_PATTERN.fullmatch(subject_id):
            errors.append(f"{SUBJECTS_FILE}:{line_number}: invalid subject id: {subject_id!r}")
            continue
        if subject_id in subject_ids:
            errors.append(f"{SUBJECTS_FILE}:{line_number}: duplicate subject id: {subject_id}")
            continue
        subject_ids.add(subject_id)
        if not name:
            errors.append(f"{SUBJECTS_FILE}:{line_number}: subject {subject_id} has no name")
        kind_valid: bool = kind in VALID_KINDS
        if not kind_valid:
            errors.append(f"{SUBJECTS_FILE}:{line_number}: invalid kind for {subject_id}: {kind!r}")
        elective_group: str | None = elective_group_raw or None
        group_valid: bool = True
        if kind == "mandatory" and elective_group is not None:
            errors.append(
                f"{SUBJECTS_FILE}:{line_number}: mandatory subject {subject_id} "
                "must not have elective_group"
            )
            group_valid = False
        elif kind == "elective":
            if elective_group is None:
                errors.append(
                    f"{SUBJECTS_FILE}:{line_number}: elective subject {subject_id} "
                    "requires elective_group"
                )
                group_valid = False
            elif elective_group not in group_ids:
                errors.append(
                    f"{SUBJECTS_FILE}:{line_number}: subject {subject_id} "
                    f"references unknown elective group: {elective_group}"
                )
                group_valid = False
        duration_valid: bool = True
        duration_terms: int = 0
        try:
            duration_terms = int(duration_raw)
        except ValueError:
            errors.append(f"{SUBJECTS_FILE}:{line_number}: invalid duration_terms for {subject_id}")
            duration_valid = False
        else:
            if duration_terms < 1:
                errors.append(
                    f"{SUBJECTS_FILE}:{line_number}: duration_terms for {subject_id} must be >= 1"
                )
                duration_valid = False
        if name and kind_valid and group_valid and duration_valid:
            subjects.append(
                Subject(
                    id=subject_id,
                    name=name,
                    kind=kind,
                    elective_group=elective_group,
                    duration_terms=duration_terms,
                )
            )
    return subjects, subject_ids


def _parse_prerequisites(
    rows: list[tuple[int, list[str]]],
    subject_ids: set[str],
    errors: list[str],
) -> tuple[dict[str, list[str]], set[tuple[str, str]]]:
    """Validate prerequisite CSV rows.

    Args:
        rows: Numbered CSV rows from the prerequisites file.
        subject_ids: Known subject identifiers.
        errors: Output list of validation messages.

    Returns:
        Prerequisite lists by subject and the set of valid prerequisite edges.
    """
    prerequisite_map: dict[str, list[str]] = {subject_id: [] for subject_id in sorted(subject_ids)}
    edges: set[tuple[str, str]] = set()
    if not rows:
        return prerequisite_map, edges
    header_line: int = rows[0][0]
    header: list[str] = rows[0][1]
    if tuple(header) != PREREQUISITE_COLUMNS:
        errors.append(
            f"{PREREQUISITES_FILE}:{header_line}: expected header {','.join(PREREQUISITE_COLUMNS)}"
        )
        return prerequisite_map, edges
    for line_number, row in rows[1:]:
        if not row or not any(cell.strip() for cell in row):
            continue
        if len(row) != 2:
            errors.append(f"{PREREQUISITES_FILE}:{line_number}: expected 2 columns")
            continue
        subject_id: str = row[0].strip()
        prerequisite_id: str = row[1].strip()
        valid: bool = True
        if subject_id not in subject_ids:
            errors.append(f"{PREREQUISITES_FILE}:{line_number}: unknown subject_id: {subject_id}")
            valid = False
        if prerequisite_id not in subject_ids:
            errors.append(
                f"{PREREQUISITES_FILE}:{line_number}: unknown prerequisite: {prerequisite_id}"
            )
            valid = False
        if subject_id == prerequisite_id:
            errors.append(f"{PREREQUISITES_FILE}:{line_number}: self-dependency: {subject_id}")
            valid = False
        edge: tuple[str, str] = (subject_id, prerequisite_id)
        if edge in edges:
            errors.append(
                f"{PREREQUISITES_FILE}:{line_number}: duplicate prerequisite: "
                f"{subject_id} -> {prerequisite_id}"
            )
            valid = False
        if valid:
            edges.add(edge)
            prerequisite_map[subject_id].append(prerequisite_id)
    return prerequisite_map, edges


def _validate_graph(
    subject_ids: set[str],
    edges: set[tuple[str, str]],
    errors: list[str],
) -> None:
    """Validate acyclicity and reachability of the prerequisite graph.

    Args:
        subject_ids: Valid subject identifiers.
        edges: Prerequisite edges as ``(prerequisite, subject)``.
        errors: Output list of validation messages.
    """
    children: dict[str, list[str]] = {subject_id: [] for subject_id in subject_ids}
    prerequisite_count: dict[str, int] = {subject_id: 0 for subject_id in subject_ids}
    for prerequisite_id, subject_id in edges:
        children[prerequisite_id].append(subject_id)
        prerequisite_count[subject_id] += 1
    indegree: dict[str, int] = dict(prerequisite_count)
    queue: list[str] = sorted(subject_id for subject_id in subject_ids if indegree[subject_id] == 0)
    processed: int = 0
    while queue:
        current: str = queue.pop(0)
        processed += 1
        for child in children[current]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if processed != len(subject_ids):
        errors.append(f"{PREREQUISITES_FILE}:1: prerequisite cycle detected")
        return
    roots: list[str] = sorted(
        subject_id for subject_id in subject_ids if prerequisite_count[subject_id] == 0
    )
    visited: set[str] = set()
    stack: list[str] = list(roots)
    while stack:
        current_subject: str = stack.pop()
        if current_subject in visited:
            continue
        visited.add(current_subject)
        stack.extend(children[current_subject])
    missing: list[str] = sorted(subject_ids - visited)
    for subject_id in missing:
        errors.append(f"{PREREQUISITES_FILE}:1: unreachable subject: {subject_id}")


def _collect_plan_errors(plan_dir: Path) -> tuple[StudyPlan | None, list[str]]:
    """Parse and validate a canonical plan directory.

    Args:
        plan_dir: Directory containing metadata and CSV files.

    Returns:
        Parsed plan when valid, and the list of validation messages.
    """
    errors: list[str] = []
    metadata: dict[str, object] = {}
    plan_path: Path = plan_dir / PLAN_FILE
    if not plan_path.is_file():
        errors.append(f"{PLAN_FILE}:1: file not found")
    else:
        try:
            raw_metadata: object = json.loads(plan_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            line: int = exc.lineno if isinstance(exc, json.JSONDecodeError) else 1
            errors.append(f"{PLAN_FILE}:{line}: invalid JSON: {exc}")
        else:
            if isinstance(raw_metadata, dict):
                metadata = cast(dict[str, object], raw_metadata)
            else:
                errors.append(f"{PLAN_FILE}:1: top-level JSON value must be an object")
    schema_value: object = metadata.get("schema_version")
    if not _is_plain_int(schema_value) or cast(int, schema_value) != SCHEMA_VERSION:
        errors.append(f"{PLAN_FILE}:1: unsupported schema_version: {schema_value!r}")
    plan_id_value: object = metadata.get("plan_id")
    if not _is_nonempty_str(plan_id_value):
        errors.append(f"{PLAN_FILE}:1: plan_id must be a non-empty string")
    name_value: object = metadata.get("name")
    if not _is_nonempty_str(name_value):
        errors.append(f"{PLAN_FILE}:1: name must be a non-empty string")
    institution_value: object = metadata.get("institution")
    if not _is_nonempty_str(institution_value):
        errors.append(f"{PLAN_FILE}:1: institution must be a non-empty string")
    duration_unit_value: object = metadata.get("duration_unit")
    if not isinstance(duration_unit_value, str) or duration_unit_value not in VALID_DURATION_UNITS:
        errors.append(f"{PLAN_FILE}:1: invalid duration_unit: {duration_unit_value!r}")
    elective_groups: list[ElectiveGroup] = _parse_groups(metadata, errors)
    group_ids: set[str] = {group.id for group in elective_groups}

    subject_rows: list[tuple[int, list[str]]] = _read_csv(plan_dir / SUBJECTS_FILE, errors)
    parsed_subjects: tuple[list[Subject], set[str]] = _parse_subjects(
        subject_rows, group_ids, errors
    )
    subjects: list[Subject] = parsed_subjects[0]
    subject_ids: set[str] = parsed_subjects[1]

    prerequisite_rows: list[tuple[int, list[str]]] = _read_csv(
        plan_dir / PREREQUISITES_FILE, errors
    )
    parsed_prerequisites: tuple[dict[str, list[str]], set[tuple[str, str]]] = _parse_prerequisites(
        prerequisite_rows, subject_ids, errors
    )
    prerequisite_lists: dict[str, list[str]] = parsed_prerequisites[0]
    edges: set[tuple[str, str]] = parsed_prerequisites[1]

    if subject_ids:
        _validate_graph(subject_ids, edges, errors)
    else:
        errors.append(f"{SUBJECTS_FILE}:1: no subjects loaded")
    for group in elective_groups:
        count: int = sum(
            1
            for subject in subjects
            if subject.kind == "elective" and subject.elective_group == group.id
        )
        if group.choose > count:
            errors.append(
                f"{PLAN_FILE}:1: elective group {group.id} choose {group.choose} "
                f"exceeds {count} subjects"
            )
    if errors:
        return None, errors
    prerequisites: dict[str, tuple[str, ...]] = {
        subject_id: tuple(sorted(prerequisite_lists.get(subject_id, [])))
        for subject_id in sorted(subject_ids)
    }
    plan: StudyPlan = StudyPlan(
        schema_version=cast(int, schema_value),
        plan_id=cast(str, plan_id_value),
        name=cast(str, name_value),
        institution=cast(str, institution_value),
        duration_unit=cast(str, duration_unit_value),
        elective_groups=tuple(elective_groups),
        subjects=tuple(subjects),
        prerequisites=prerequisites,
    )
    return plan, errors


def validate_plan_dir(plan_dir: Path) -> list[str]:
    """Validate a canonical plan directory and return error messages.

    Args:
        plan_dir: Directory containing metadata and CSV files.

    Returns:
        Validation messages; empty when the plan is valid.
    """
    return _collect_plan_errors(plan_dir)[1]


def load_plan(plan_dir: Path) -> StudyPlan:
    """Load and validate a canonical plan directory.

    Args:
        plan_dir: Directory containing metadata and CSV files.

    Returns:
        The validated study plan.

    Raises:
        PlanValidationError: When the dataset violates any validation rule.
    """
    result: tuple[StudyPlan | None, list[str]] = _collect_plan_errors(plan_dir)
    plan: StudyPlan | None = result[0]
    errors: list[str] = result[1]
    if errors or plan is None:
        raise PlanValidationError(errors or ["plan dataset could not be loaded"])
    return plan
