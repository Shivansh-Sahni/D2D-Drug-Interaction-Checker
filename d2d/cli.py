"""CLI for the demo, local analysis and table preparation."""

import argparse
import csv
import json
from pathlib import Path
from xml.etree.ElementTree import ParseError

from .engine import DEMO, ROOT, Checker
from .prepare import prepare


def report(result):
    print(result["notice"])
    for m in result["mentions"]:
        print(
            f"{m['mention']} → {m['variant']} → {m['canonical']} ({m['source']}, edits={m['edits']})"
        )
    for m in result["ambiguous"]:
        print(f"Unresolved: {m['mention']} → {', '.join(m['candidates'])}")
    print(
        f"{len(result['drugs'])} distinct drugs · pairs checked: {result['pairs_checked']} · "
        f"matched pairs: {len(result['interactions'])}"
    )
    for pair in result["interactions"]:
        print(" ↔ ".join(pair["drugs"]))
        for record in pair["records"]:
            label = record["severity"]
            print(
                "  "
                + (f"[{label}] " if label else "")
                + (record["description"] or "Description unavailable")
            )


def main():
    parser = argparse.ArgumentParser(
        prog="d2d", description="Local research prototype. Use synthetic text only."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="run the bundled four-drug example")
    check = sub.add_parser("check", help="screen a synthetic text file using local tables")
    check.add_argument("note", type=Path)
    check.add_argument(
        "--tables",
        required=True,
        type=Path,
        help="directory with all_drugs.csv and interaction_data.csv",
    )
    check.add_argument("--words", type=Path, default=ROOT / "words.txt")
    for command in (demo, check):
        command.add_argument("--json", action="store_true", help="print a structured report")
        command.add_argument("--min-length", type=int, default=5)
        command.add_argument(
            "--max-edits", type=int, default=3, help="set 0 for exact matches only"
        )
        command.add_argument("--csv", type=Path, help="write mention evidence to a new CSV file")
    build = sub.add_parser("prepare", help="convert a local DrugBank XML file to CSV tables")
    build.add_argument("xml", type=Path)
    build.add_argument("output", type=Path)
    serve = sub.add_parser("serve", help="launch the synthetic web demo on localhost")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            total, count = prepare(args.xml, args.output)
            print(f"Wrote {total} drugs and {count} interaction rows to {args.output}")
            return
        if args.command == "serve":
            try:
                import uvicorn

                from .api import app
            except ImportError:
                parser.error("Install the web extra with python -m pip install '.[web]'")
            uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
            return
        if args.command == "demo":
            checker = Checker.demo()
            note = DEMO / "note.txt"
        else:
            checker = Checker(
                args.tables / "all_drugs.csv", args.tables / "interaction_data.csv", args.words
            )
            note = args.note
        result = checker.check(
            note.read_text(encoding="utf-8-sig"), args.min_length, args.max_edits
        )
        result["dataset"] = "bundled synthetic demo" if args.command == "demo" else "local tables"
        if args.csv:
            with args.csv.open("x", encoding="utf-8", newline="") as out:
                writer = csv.DictWriter(
                    out, ["mention", "start", "end", "variant", "source", "canonical", "edits"]
                )
                writer.writeheader()
                writer.writerows(result["mentions"])
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(result["dataset"].upper())
            report(result)
    except (OSError, ValueError, csv.Error, ParseError) as error:
        parser.error(str(error))
