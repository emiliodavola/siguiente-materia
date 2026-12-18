"""Tests for the canonical study-plan loader and validator."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import cast

import pytest

from siguiente_materia.plan import (
    ElectiveGroup,
    PlanValidationError,
    StudyPlan,
    load_plan,
    validate_plan_dir,
)

PLAN_DIR: Path = Path(__file__).resolve().parents[1] / "data" / "plans" / "2005"


def _copy_plan(tmp_path: Path) -> Path:
    """Copy the committed Plan 2005 dataset into a temporary directory.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        Path to the copied plan directory.
    """
    destination: Path = tmp_path / "plan"
    shutil.copytree(PLAN_DIR, destination)
    return destination


def _append_line(path: Path, line: str) -> None:
    """Append one line to a UTF-8 text file.

    Args:
        path: File to modify.
        line: Line to append, including its trailing newline.
    """
    path.write_text(path.read_text(encoding="utf-8") + line, encoding="utf-8")


def _assert_error(plan_dir: Path, fragment: str) -> None:
    """Assert that validating a plan directory reports the expected error.

    Args:
        plan_dir: Plan directory to validate.
        fragment: Lowercase substring expected in one of the errors.
    """
    errors: list[str] = validate_plan_dir(plan_dir)
    assert errors, "validator should report at least one error"
    assert any(fragment in error.lower() for error in errors), errors


def test_plan_2005_is_valid_and_loads() -> None:
    """The committed Plan 2005 dataset validates and loads."""
    plan: StudyPlan = load_plan(PLAN_DIR)
    assert plan.plan_id == "2005"
    assert plan.duration_unit == "term"
    assert plan.elective_groups == (ElectiveGroup(id="optativas", choose=2),)
    ids: set[str] = {subject.id for subject in plan.subjects}
    assert len(ids) == 48
    assert "bioestadistica" in ids
    assert "biometria" not in ids
    assert "diseno_experimental_y_analisis_de_la_varianza" in ids
    mandatory_count: int = sum(1 for subject in plan.subjects if subject.kind == "mandatory")
    elective_count: int = sum(1 for subject in plan.subjects if subject.kind == "elective")
    assert mandatory_count == 42
    assert elective_count == 6
    assert plan.prerequisites["curso_de_ingreso"] == ()
    assert all(subject.duration_terms == 1 for subject in plan.subjects)
    assert validate_plan_dir(PLAN_DIR) == []


def test_optative_prerequisites_are_recorded() -> None:
    """The six optatives have the confirmed prerequisite sets."""
    plan: StudyPlan = load_plan(PLAN_DIR)
    expected: dict[str, set[str]] = {
        "bioestadistica": {"introduccion_a_la_biometria"},
        "estadistica_actuarial_y_de_seguros": {
            "analisis_demografico",
            "introduccion_a_la_economia",
        },
        "tecnicas_de_investigacion_en_ciencias_sociales": {
            "metodologia_de_la_investigacion",
            "seminario_de_aplicaciones_estadisticas_1",
            "metodos_estadisticos_no_parametricos",
        },
        "psicometria": {
            "metodologia_de_la_investigacion",
            "metodos_estadisticos_no_parametricos",
        },
        "econometria": {
            "introduccion_a_la_economia",
            "estadistica_inferencial_2",
        },
        "tecnicas_de_muestreo_aplicado": {
            "tecnicas_de_investigacion_de_mercado",
            "teoria_y_tecnicas_de_muestreo",
            "estadistica_aplicada_al_control_de_la_calidad",
            "introduccion_a_la_opinion_publica",
        },
    }
    for subject_id, prerequisites in expected.items():
        assert set(plan.prerequisites[subject_id]) == prerequisites


def test_duplicate_subject_id_is_rejected(tmp_path: Path) -> None:
    """Duplicate subject identifiers fail validation.

    Args:
        tmp_path: Temporary directory provided by pytest.
    """
    plan: Path = _copy_plan(tmp_path)
    _append_line(
        plan / "subjects.csv",
        "algebra_1,Álgebra duplicada,mandatory,,1\n",
    )
    _assert_error(plan, "duplicate subject id")
    with pytest.raises(PlanValidationError):
        load_plan(plan)


def test_unknown_prerequisite_is_rejected(tmp_path: Path) -> None:
    """Prerequisites must reference existing subjects.

    Args:
        tmp_path: Temporary directory provided by pytest.
    """
    plan: Path = _copy_plan(tmp_path)
    _append_line(plan / "prerequisites.csv", "algebra_1,no_existe\n")
    _assert_error(plan, "unknown prerequisite")


def test_self_dependency_is_rejected(tmp_path: Path) -> None:
    """A subject cannot be its own prerequisite.

    Args:
        tmp_path: Temporary directory provided by pytest.
    """
    plan: Path = _copy_plan(tmp_path)
    _append_line(plan / "prerequisites.csv", "algebra_1,algebra_1\n")
    _assert_error(plan, "self-dependency")


def test_duplicate_prerequisite_is_rejected(tmp_path: Path) -> None:
    """The same prerequisite edge cannot be repeated.

    Args:
        tmp_path: Temporary directory provided by pytest.
    """
    plan: Path = _copy_plan(tmp_path)
    _append_line(plan / "prerequisites.csv", "algebra_1,curso_de_ingreso\n")
    _assert_error(plan, "duplicate prerequisite")


def test_prerequisite_cycle_is_rejected(tmp_path: Path) -> None:
    """The prerequisite graph must be acyclic.

    Args:
        tmp_path: Temporary directory provided by pytest.
    """
    plan: Path = _copy_plan(tmp_path)
    _append_line(plan / "prerequisites.csv", "curso_de_ingreso,algebra_1\n")
    _assert_error(plan, "cycle")


def test_unknown_elective_group_is_rejected(tmp_path: Path) -> None:
    """Elective subjects must reference a known elective group.

    Args:
        tmp_path: Temporary directory provided by pytest.
    """
    plan: Path = _copy_plan(tmp_path)
    subjects_path: Path = plan / "subjects.csv"
    subjects_text: str = subjects_path.read_text(encoding="utf-8")
    original: str = "bioestadistica,Bioestadística,elective,optativas,1"
    assert original in subjects_text
    subjects_path.write_text(
        subjects_text.replace(original, "bioestadistica,Bioestadística,elective,otro_grupo,1"),
        encoding="utf-8",
    )
    _assert_error(plan, "unknown elective group")


def test_invalid_subject_kind_and_duration_are_rejected(tmp_path: Path) -> None:
    """Invalid subject kind and duration fail validation.

    Args:
        tmp_path: Temporary directory provided by pytest.
    """
    plan: Path = _copy_plan(tmp_path)
    _append_line(plan / "subjects.csv", "materia_invalida,Materia inválida,otro,,0\n")
    _assert_error(plan, "invalid kind")
    _assert_error(plan, "duration_terms")


def test_elective_group_choose_cannot_exceed_subjects(tmp_path: Path) -> None:
    """An elective group cannot require more subjects than it contains.

    Args:
        tmp_path: Temporary directory provided by pytest.
    """
    plan: Path = _copy_plan(tmp_path)
    metadata_path: Path = plan / "plan.json"
    metadata: dict[str, object] = cast(
        dict[str, object], json.loads(metadata_path.read_text(encoding="utf-8"))
    )
    groups: list[dict[str, object]] = cast(list[dict[str, object]], metadata["elective_groups"])
    groups[0]["choose"] = 7
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    _assert_error(plan, "choose")
