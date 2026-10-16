"""python -m hyperion.evaluation freeze|run; never opens SQL or network clients."""

import argparse
import asyncio
import json
from pathlib import Path
from typing import cast

from hyperion.evaluation.runner import freeze_capture, run_comparison


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("freeze")
    freeze.add_argument("--source", type=Path, required=True)
    freeze.add_argument("--out", type=Path, required=True)
    run = commands.add_parser("run")
    run.add_argument("--dataset", type=Path, required=True)
    run.add_argument("--policies", default="familiar-only,legacy,evidence-v1")
    run.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "freeze":
            result = freeze_capture(args.source, args.out)
            print(json.dumps({"status": "complete", "dataset_version": result["dataset_version"]}))
        else:
            result = asyncio.run(
                run_comparison(args.dataset, args.out, tuple(args.policies.split(",")))
            )
            print(
                json.dumps(
                    {
                        "status": "complete",
                        "catalog_count": result["catalog_count"],
                        "arm_count": len(cast(list[object], result["arms"])),
                    }
                )
            )
    except (ValueError, KeyError, TypeError, OSError):
        # Private payload values and SQL/provider configuration never enter diagnostics.
        parser.exit(1, "Evaluation refused: invalid dataset, output or replay contract.\n")


if __name__ == "__main__":
    main()
