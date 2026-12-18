"""Serve the local-first UI and stateless JSON API."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from siguiente_materia.plan import PlanValidationError, StudyPlan, load_plan
from siguiente_materia.web import PlanMetadata, UIServer, create_server, load_plan_metadata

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
        description="Serve the local-first Siguiente materia UI and JSON API."
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Interface to bind (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port to bind (default: 8000).",
    )
    parser.add_argument(
        "--plan-dir",
        type=Path,
        default=DEFAULT_PLAN_DIR,
        help="Canonical plan directory (default: data/plans/2005).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Load the plan and serve the UI until interrupted.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        Process exit code.
    """
    args: argparse.Namespace = parse_args(argv)
    plan_dir: Path = args.plan_dir
    try:
        plan: StudyPlan = load_plan(plan_dir)
        metadata: PlanMetadata = load_plan_metadata(plan_dir)
        host: str = str(args.host)
        port: int = int(args.port)
        server: UIServer = create_server(plan, metadata=metadata, host=host, port=port)
    except (PlanValidationError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    bound_host: str = str(server.server_address[0])
    bound_port: int = int(server.server_address[1])
    print(
        f"Serving Siguiente materia UI at http://{bound_host}:{bound_port}/",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
