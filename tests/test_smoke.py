"""Smoke tests for the package bootstrap."""

import siguiente_materia


def test_package_has_docstring() -> None:
    """The installed package is importable and documents itself."""
    assert siguiente_materia.__doc__
