"""Archive the outcomes of a complete synthetic pair without copying identifiable material."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_release import audit_scene
from scripts.prepare_demo import write_json
from sightline.demo import install_demo
from sightline.sensitivity import sensitivity
from sightline.storage import Store

KEYS = ("correct", "answered", "scored", "away", "false_shelf", "on_shelf_ms", "dwell_delta_ms")


def record(source: Path) -> dict:
    with TemporaryDirectory() as directory:
        db = Store(Path(directory), source)
        install_demo(db)
        paired = sensitivity(db)
        outputs = {}
        for side in ("first", "second"):
            study = paired[side]
            path = db.path(study["media_id"]).parent
            audit_scene(path)
            runs = {}
            for pair in paired["pairs"]:
                r = next(r for r in study["runs"] if r["id"] == pair[side])
                run = r["result"]
                runs[pair["variant"]] = {
                    "model": run["model"],
                    "version": run["version"],
                    "elapsed_ms": r["elapsed_ms"],
                    "metadata": run["metadata"],
                    "metrics": {k: r["metrics"][k] for k in KEYS},
                    "zones": [o["zone"] for o in run["observations"]],
                }
            outputs[study["id"]] = {
                "sha256": study["media"]["digest"],
                "layout": study["layout"],
                "runs": runs,
            }
        return {
            "reference": paired["first"]["reference"],
            "windows_ms": paired["first"]["windows"],
            "studies": outputs,
            "swap": {
                p["variant"]: {
                    k: v for k, v in p.items() if k not in ("first", "second", "method", "variant")
                }
                for p in paired["pairs"]
            },
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--rig-report", type=Path)
    args = parser.parse_args()
    evidence = record(args.source)
    if args.rig_report:
        evidence["rig"] = json.loads(args.rig_report.read_bytes())["summary"]
    write_json(args.destination, evidence)
