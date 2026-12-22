#!/usr/bin/env python3
"""Audit Cycles settings and explain each risky value, with the reason and the fix.

Inside Blender, audit the open file:

    blender -b shot.blend --python-exit-code 1 --python audit_settings.py -- --intent final

Outside Blender, audit a snapshot saved earlier with --dump:

    python audit_settings.py --settings out/settings.json --intent final

Exit codes: 0 no finding at or above --fail-on, 1 at least one such finding, 2 bad arguments.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cycles_core import INTENTS, SEVERITIES, audit, worst_severity  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="audit_settings.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--intent", choices=INTENTS, default="final", help="what the render is for (default final)")
    parser.add_argument("--settings", help="settings snapshot JSON; required outside Blender")
    parser.add_argument("--dump", help="inside Blender, also write the settings snapshot here")
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    parser.add_argument("--report", help="write findings as JSON to this file")
    parser.add_argument("--fail-on", choices=(*SEVERITIES, "never"), default="warning",
                        help="lowest severity that makes the exit code 1 (default warning)")
    return parser


def format_text(findings) -> str:
    if not findings:
        return "no findings"
    lines = []
    for item in findings:
        lines += [f"[{item.severity}] {item.rule}: {item.message}",
                  f"    why: {item.reason}", f"    fix: {item.fix}"]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    if args.settings:
        try:
            snapshot = json.loads(Path(args.settings).read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            print(f"audit_settings: cannot read snapshot: {error}", file=sys.stderr)
            return 2
    else:
        try:
            import bpy
            from cycles_bpy import collect_settings
        except ImportError:
            print("audit_settings: outside Blender, pass --settings snapshot.json", file=sys.stderr)
            return 2
        snapshot = collect_settings(bpy.context.scene)
        if args.dump:
            path = Path(args.dump)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")

    findings = audit(snapshot, args.intent)
    payload = {"intent": args.intent, "findings": [f.as_dict() for f in findings]}
    print(json.dumps(payload, indent=2) if args.json else format_text(findings))
    if args.report:
        path = Path(args.report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if args.fail_on != "never" and worst_severity(findings) >= SEVERITIES.index(args.fail_on):
        return 1
    return 0


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.exit(main(argv))
