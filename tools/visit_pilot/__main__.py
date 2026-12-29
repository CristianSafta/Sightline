"""Offline commands for the two-row visit pilot. No camera or model calls."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .scoring import evaluate
from .study import REFERENCE_ROLES, SPLITS, forms, plan, require, roster, seal


def save(path, body):
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(body, indent=2, allow_nan=False) + "\n")


def describe(report):
    tag = "Synthetic rehearsal only. " if report["synthetic"] else ""
    link = report["methods"]["candidate"]["link"]
    paired = report["matched_openings"]
    lift = report["removal"]
    print(f"{tag}{report['recorded']} of {report['planned']} {report['split']} visits recorded.")
    print(
        f"{link['correct']} of {link['eligible']} known links correct, {link['wrong']} wrong, "
        f"{link['unresolved']} unresolved. {link['unknown_reference']} links lack a reference."
        if link["eligible"]
        else "No links have both references."
    )
    if paired["pairs"]:
        methods = paired["methods"]
        print(
            f"Across {paired['pairs']} matched pairs, the candidate got both opening rows right in "
            f"{methods['candidate']['both_correct']}, the head estimate in "
            f"{methods['head_plus_hand']['both_correct']}."
        )
    print(
        f"{lift['misses']} of {lift['positives']} removals missed."
        if lift["positives"]
        else "No confirmed removals.",
        f"{lift['false_claims']} false removal claims on {lift['negatives']} controls."
        if lift["negatives"]
        else "No confirmed controls.",
    )


# Completely artificial reference, candidate and head labels. No cue lookup.
# Reference columns are opening, reached row, side-view state, later look and end visibility.
# Candidate columns are opening, reached row, item estimate and later look.
FIXTURE = (
    ("AARAV", "AARA", "A"),
    ("ABHBC", "ABHB", "B"),
    ("BAOBC", "BAUA", "A"),
    ("BBGBV", "BBRB", "B"),
    ("AATAV", "BASA", "A"),
    ("BNPIV", "UAHX", "A"),
    ("XNNXV", "XNSX", "X"),
    ("UASUU", "AASA", "B"),
    ("AUUUU", "BUUU", "U"),
    ("BARAV", "BASA", "A"),
    ("AAHBU", "UUUU", "A"),
    ("INPIV", "XNSX", "X"),
)


def rehearse(root):
    def fill(path, values):
        answers = {row[0]: row for row in values}
        with path.open("r", encoding="utf-8", newline="") as f:
            header, *rows = csv.reader(f)
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(answers[row[0]] for row in rows)

    plan(root, 1, 2, late=True, synthetic=True)
    for split in SPLITS:
        meta, routes = roster(root, split)
        slots = list(dict.fromkeys(r["slot"] for r in routes))
        records = {role: [] for role in forms(True)}
        for i, r in enumerate(routes):
            ref, pred, head = FIXTURE[i % len(FIXTURE)]
            if slots.index(r["slot"]) == 1 and pred == "UAHX":
                pred = "BNSX"
            for k, value in dict(
                eye=ref[0] + ref[3],
                side=ref[1:3],
                view=ref[4],
                head=head,
                opening=pred[0],
                hand=pred[1:3],
                later=pred[3],
            ).items():
                records[k].append([r[k], *value])

        fill(root / "private" / (split + "-status.csv"), ([r["capture"], "Y"] for r in routes))
        for role in REFERENCE_ROLES:
            fill(root / split / (role + ".csv"), records[role])
        seal(root, split)
        for role in forms(meta["late"]):
            if role not in REFERENCE_ROLES:
                fill(root / split / (role + ".csv"), records[role])
    report, counts = evaluate(root, "held-out", export=True)
    save(root / "rehearsal.json", report)
    save(root / "rehearsal-counts.json", counts)
    return report


def main(args=None):
    cli = argparse.ArgumentParser(prog="python -m tools.visit_pilot", description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    for key, title in (
        ("rehearse", "Build a synthetic example and score two held-out slots"),
        ("plan", "Assign volunteer slots and generate private cards plus reference forms"),
        ("seal", "Check reference forms and release independent answer forms"),
        ("score", "Score sealed forms and optionally export counts for Shopper"),
    ):
        sub = commands.add_parser(key, help=title)
        sub.add_argument("folder", type=Path, help="Pilot folder, new for rehearse or plan")
        if key == "plan":
            sub.add_argument(
                "--practice", type=int, required=True, metavar="N", help="Practice volunteers"
            )
            sub.add_argument(
                "--held-out", type=int, required=True, metavar="N", help="Evaluation volunteers"
            )
            sub.add_argument(
                "--late", action="store_true", help="Cross both later looks, giving 48 visits per person"
            )
        if key in ("seal", "score"):
            sub.add_argument("--split", choices=SPLITS, required=True)
        if key == "score":
            sub.add_argument("--report", type=Path, help="New aggregate JSON file, defaults to stdout")
            sub.add_argument("--counts", type=Path, help="New prediction-only Shopper counts JSON")
    opts = cli.parse_args(args)
    try:
        if opts.command == "plan":
            plan(opts.folder, opts.practice, opts.held_out, opts.late)
            print("Keep private cards, routing, status and slot assignments with the coordinator.")
        elif opts.command == "rehearse":
            describe(rehearse(opts.folder))
            print("See rehearsal.json and rehearsal-counts.json.")
        elif opts.command == "seal":
            seal(opts.folder, opts.split)
            print("References sealed. Give each reader only the matching form and isolated inputs.")
        else:
            report, counts = evaluate(opts.folder, opts.split, export=opts.counts is not None)
            outputs = [p.resolve() for p in (opts.counts, opts.report) if p is not None]
            require(
                len(set(outputs)) == len(outputs) and not any(p.exists() for p in outputs),
                "Choose distinct new output files.",
            )
            require(all(p.parent.is_dir() for p in outputs), "Choose existing output folders.")
            if opts.counts is not None:
                save(opts.counts, counts)
            if opts.report is not None:
                save(opts.report, report)
                describe(report)
            else:
                print(json.dumps(report, indent=2, allow_nan=False))
    except FileExistsError:
        cli.error("Output already exists. Existing pilots and outputs are never overwritten.")
    except (OSError, KeyError, TypeError, csv.Error, UnicodeError, json.JSONDecodeError):
        cli.error("Missing, unreadable or invalid pilot file. Check the private plan, split and forms.")
    except ValueError as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
