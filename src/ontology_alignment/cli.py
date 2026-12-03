"""Generate candidates; final choices are entered directly into Excel."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from .core import (DEFAULT_MINIMUM, DEFAULT_TOP_K, MODEL_CACHE, OUTPUT_ROOT,
                      LocalEncoder, build_run, create_run_directory, setup_model)
from .workbook import write_workbook


def save_input_snapshots(run, output):
    payload = run["payload"]
    roles = ("source", "lower")
    originals = [Path(payload[role]["path"]) for role in roles]
    same_name = originals[0].name.casefold() == originals[1].name.casefold()

    snapshots = []
    for role, original in zip(roles, originals):
        data = original.read_bytes()
        if sha256(data).hexdigest() != payload[role]["sha256"]:
            raise ValueError(f"{role.capitalize()} input changed during alignment: {original.name}")
        folder = Path("inputs") / role if same_name else Path("inputs")
        relative = folder / original.name
        snapshots.append((role, relative, data))

    for role, relative, data in snapshots:
        destination = output / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with destination.open("xb") as handle:
                handle.write(data)
        except FileExistsError:
            if destination.read_bytes() != data:
                raise ValueError(f"A different input snapshot already exists: {destination}")
        payload[role]["snapshot"] = relative.as_posix()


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
    align.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    align.add_argument("--minimum", type=float, default=DEFAULT_MINIMUM)
    args = parser.parse_args(argv)
    try:
        if args.command == "setup-model":
            setup_model(args.model_cache_dir)
            print(f"Snowflake model weights stored in {args.model_cache_dir}")
        else:
            run = build_run(args.source, args.lower, args.source_namespace, args.lower_namespace,
                            LocalEncoder(args.model_cache_dir), top_k=args.top_k,
                            minimum=args.minimum)
            output = create_run_directory(args.output_root, args.label)
            save_input_snapshots(run, output)
            write_workbook(run, output / "candidates.xlsx")
            (output / "run.json").write_text(json.dumps(run, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
            payload = run["payload"]
            print(json.dumps({"output_dir": str(output), "candidates": len(payload["candidates"]),
                              "alternatives": len(payload["alternatives"])}))
        return 0
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
