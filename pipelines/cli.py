"""Command line entry point: `python -m pipelines.cli <command>`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pipelines import store
from pipelines.config import KitError, ensure_dirs, settings
from pipelines.runner import run_pipeline
from pipelines.steps.video_plan import resolve_ffprobe
from pipelines.steps.video_render import resolve_ffmpeg


def _print_items(rows: list[dict]) -> None:
    if not rows:
        print("(no rows)")
        return
    header = f"{'status':<17}{'kind':<7}{'platform':<11}{'sku':<14}title"
    print(header)
    print("-" * len(header))
    for row in rows:
        title = (row.get("title") or row.get("body") or "").replace("\n", " ")[:52]
        print(f"{row['status']:<17}{row['kind']:<7}{row['platform']:<11}{row['sku']:<14}{title}")


def cmd_doctor(_: argparse.Namespace) -> int:
    s = settings()
    ok = True
    print(f"python           {sys.version.split()[0]}")
    print(f"kit root         {Path(__file__).resolve().parent.parent}")

    try:
        ffmpeg = resolve_ffmpeg(s)
        print(f"ffmpeg           {ffmpeg}")
    except KitError as exc:
        ok = False
        print(f"ffmpeg           MISSING\n{exc}")

    ffprobe = resolve_ffprobe(s.ffmpeg_path)
    print(f"ffprobe          {ffprobe or 'MISSING (shot lengths will be assumed)'}")

    print(f"provider mode    {s.provider_mode}")
    print(f"advidai          {'configured' if s.has_advidai else 'not configured'}")
    print(f"llm              {s.llm_base_url or 'not configured'} / {s.llm_model if s.has_llm else '-'}")
    if s.has_backend_media:
        from pipelines.services.backend_media import BackendMediaClient

        reachable = BackendMediaClient(s.backend_media_base_url).health()
        print(f"backend_media    {s.backend_media_base_url} ({'reachable' if reachable else 'UNREACHABLE'})")
    else:
        print("backend_media    not configured (voiceover/captions fall back to shot text)")
    print(f"db               {s.db_path}")

    try:
        ensure_dirs(s)
        store.init_db(s)
        print("db init          ok")
    except OSError as exc:
        ok = False
        print(f"db init          FAILED: {exc}")

    print("\nresult:", "ok" if ok else "attention needed")
    return 0 if ok else 1


def cmd_init(_: argparse.Namespace) -> int:
    s = settings()
    ensure_dirs(s)
    path = store.init_db(s)
    print(f"ready. db={path}")
    print(f"assets={s.assets_dir}")
    print(f"exports={s.exports_dir}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    result = run_pipeline(
        args.manifest,
        mode=args.mode,
        skip=args.skip,
        render_video=args.render_video,
        voiceover=args.voiceover,
    )
    print(f"run      {result['run_id']}")
    print(f"client   {result['client']} / {result['sku']}   mode={result['mode']}")
    print(f"rows     {result['inserted']}   stats={result['stats']}")
    for warning in result["warnings"]:
        print(f"WARN     {warning}")
    print(f"\nnext:    python -m pipelines.cli list --sku {result['sku']}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    s = settings()
    store.init_db(s)
    rows = store.list_items(s, status=args.status, sku=args.sku, limit=args.limit)
    _print_items(rows)
    print(f"\n{len(rows)} row(s)")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    s = settings()
    store.init_db(s)
    if args.id:
        changed = store.set_status(s, args.id, args.status, args.note or "")
        if not changed:
            raise KitError(f"No row with id {args.id}")
        print(f"{args.id} -> {args.status}")
        return 0

    targets = store.list_items(s, status=args.from_status, sku=args.sku, limit=10000)
    if not targets:
        raise KitError("No rows matched. Pass --id, or --sku with --from-status.")
    changed = sum(1 for row in targets if store.set_status(s, row["id"], args.status, args.note or ""))
    print(f"{changed} row(s) -> {args.status}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    s = settings()
    store.init_db(s)
    out = Path(args.out).expanduser().resolve() if args.out else None
    path = store.export_csv(s, out)
    print(f"csv {path}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from web.server import serve

    serve(host=args.host, port=args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="content-kit",
        description="Thin control plane for content-auto-kit workflows.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="check runtime, ffmpeg and provider config").set_defaults(func=cmd_doctor)
    sub.add_parser("init", help="create db and working directories").set_defaults(func=cmd_init)

    run = sub.add_parser("run", help="run one SKU manifest end to end")
    run.add_argument("--manifest", required=True)
    run.add_argument("--mode", choices=["auto", "mock", "llm", "advidai"], default=None)
    run.add_argument("--skip", default="", help="comma list: scenes,copy,video")
    run.add_argument("--render-video", action="store_true", help="also encode videos with ffmpeg")
    run.add_argument(
        "--voiceover",
        action="store_true",
        help="synthesize English voiceover via backend_media and burn its aligned captions",
    )
    run.set_defaults(func=cmd_run)

    lst = sub.add_parser("list", help="list content rows")
    lst.add_argument("--status", default=None)
    lst.add_argument("--sku", default=None)
    lst.add_argument("--limit", type=int, default=200)
    lst.set_defaults(func=cmd_list)

    review = sub.add_parser("review", help="approve or reject rows")
    review.add_argument("--id", default=None)
    review.add_argument("--sku", default=None)
    review.add_argument("--from-status", default="ready_for_review")
    review.add_argument("--status", required=True, choices=list(store.VALID_STATUSES))
    review.add_argument("--note", default="")
    review.set_defaults(func=cmd_review)

    export = sub.add_parser("export", help="export the review CSV")
    export.add_argument("--out", default=None)
    export.set_defaults(func=cmd_export)

    serve_cmd = sub.add_parser("serve", help="start the thin review UI")
    serve_cmd.add_argument("--host", default="127.0.0.1")
    serve_cmd.add_argument("--port", type=int, default=8787)
    serve_cmd.set_defaults(func=cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows consoles default to a legacy codepage and mangle UTF-8 output
    # (em dashes, accents). Force UTF-8 so CLI output matches what is stored.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass

    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KitError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
