"""Command line: stormrisk fetch | build | lookup."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, config, sources


def _cmd_fetch(args: argparse.Namespace) -> int:
    paths = sources.fetch(Path(args.cache))
    for family, path in paths.items():
        print(f"{family}: {path}")
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    from .pipeline import build

    paths = _data_paths(args)
    if not paths:
        print("No data found. Run `stormrisk fetch` first.", file=sys.stderr)
        return 1
    for family, path in sorted(paths.items()):
        print(f"Using {family}: {path.name}")
    reports = sources.load_reports(paths)
    print(f"Loaded {len(reports):,} reports. Fitting and testing (this takes a minute)...")
    evaluation = build(reports, Path(args.out), test_start=args.test_start)
    print(Path(args.out, "evaluation.md").read_text(encoding="utf-8"))
    print(f"Wrote {args.out}/risk_cells.json for {evaluation['cells']:,} cells.")
    return 0


def _cmd_export_site(args: argparse.Namespace) -> int:
    from .sitedata import export

    out = Path(args.out)
    if not (out / "risk_cells.json").exists():
        print("No model output found. Run `stormrisk build` first.", file=sys.stderr)
        return 1
    reports = sources.load_reports(_data_paths(args))
    meta = export(reports, out, Path(args.site_out))
    print(f"Wrote site data to {args.site_out}: {json.dumps(meta)}")
    return 0


def _data_paths(args: argparse.Namespace) -> dict:
    paths = sources.find_local(Path(args.cache))
    if getattr(args, "only_seed", False):
        paths = {f: p for f, p in paths.items() if p.parent == sources.SEED_DIR}
    return paths


def _cmd_lookup(args: argparse.Namespace) -> int:
    from .lookup import format_text, lookup

    out = Path(args.out)
    if not (out / "risk_cells.json").exists():
        print("No model output found. Run `stormrisk build` first.", file=sys.stderr)
        return 1
    result = lookup(out, args.lat, args.lon, with_history=not args.no_history)
    print(json.dumps(result, indent=2) if args.json else format_text(result))
    return 0 if "error" not in result else 2


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stormrisk", description=__doc__)
    parser.add_argument("--version", action="version", version=f"stormrisk {__version__}")
    parser.add_argument("--cache", default="data/raw", help="where downloaded NOAA files go")
    parser.add_argument("--out", default="out", help="where model output goes")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("fetch", help="download the newest NOAA SPC report files")

    b = sub.add_parser("build", help="fit, test on held-out years, and export the risk grid")
    b.add_argument("--test-start", type=int, default=config.TEST_START_YEAR)
    b.add_argument("--only-seed", action="store_true", help="use only the bundled tornado file")

    ex = sub.add_parser("export-site", help="write the static data files the website loads")
    ex.add_argument("--site-out", default="site/public/data")
    ex.add_argument("--only-seed", action="store_true", help="use only the bundled tornado file")

    lk = sub.add_parser("lookup", help="storm risk for a latitude and longitude")
    lk.add_argument("lat", type=float)
    lk.add_argument("lon", type=float)
    lk.add_argument("--json", action="store_true")
    lk.add_argument("--no-history", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows consoles may not be UTF-8; never crash on a dash or accent.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = make_parser().parse_args(argv)
    handler = {
        "fetch": _cmd_fetch,
        "build": _cmd_build,
        "export-site": _cmd_export_site,
        "lookup": _cmd_lookup,
    }[args.command]
    return handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
