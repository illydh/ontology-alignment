"""Generate candidates; final choices are entered directly into Excel."""

import argparse
import json
from pathlib import Path
import sys

from .core_v1 import LocalEncoder, build_run, setup_model
from .paths_v1 import MODEL_CACHE, OUTPUT_ROOT, create_run_directory
from .workbook_v1 import write_workbook


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate local ontology alignment candidates")
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("setup-model", help="Download the pinned Snowflake model once")
    setup.add_argument("--model-cache-dir", type=Path, default=MODEL_CACHE)
    align = commands.add_parser("align", help="Generate Excel candidates with manual selection rows below")
    for arg in ("source", "lower", "source-namespace", "lower-namespace"):
        align.add_argument("--" + arg, required=True)
    align.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    align.add_argument("--label", default="alignment")
    align.add_argument("--model-cache-dir", type=Path, default=MODEL_CACHE)
    align.add_argument("--top-k", type=int, default=5)
    align.add_argument("--minimum", type=float, default=.65)
    align.add_argument("--name-weight", type=float, default=.4)
    args = parser.parse_args(argv)
    try:
        if args.command == "setup-model":
            setup_model(args.model_cache_dir)
            print(f"Snowflake model weights stored in {args.model_cache_dir}")
        else:
            run = build_run(args.source, args.lower, args.source_namespace, args.lower_namespace,
                            LocalEncoder(args.model_cache_dir), top_k=args.top_k,
                            minimum=args.minimum, name_weight=args.name_weight)
            output = create_run_directory(args.output_root, args.label)
            write_workbook(run, output / "candidates_v1.xlsx")
            (output / "run_v1.json").write_text(json.dumps(run, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
            print(json.dumps({"output_dir": str(output), "candidates": len(run["payload"]["candidates"])}))
        return 0
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
