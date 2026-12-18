"""Validate a canonical study-plan directory."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from siguiente_materia.plan import validate_plan_dir

ROOT: Path = Path(__file__).resolve().parents[1]
DEFAULT_PLAN_DIR: Path = ROOT / "data" / "plans" / "2005"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        Parsed arguments.
    """
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Validate a canonical study-plan directory."
    )
    parser.add_argument(
        "plan_dir",
        nargs="?",
        type=Path,
        default=DEFAULT_PLAN_DIR,
        help="Plan directory to validate (default: Plan 2005).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Validate the selected plan directory and report errors.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        ``0`` when the plan is valid, ``1`` otherwise.
    """
    args: argparse.Namespace = parse_args(argv)
    plan_dir: Path = args.plan_dir
    errors: list[str] = validate_plan_dir(plan_dir)
    for error in errors:
        print(error)
    if errors:
        print(f"{len(errors)} validation error(s) found", file=sys.stderr)
        return 1
    print(f"Plan dataset is valid: {plan_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
