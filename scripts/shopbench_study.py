"""Regenerate the Experiments summary from released development predictions, offline."""

import json
from pathlib import Path

from scripts.shopbench_score import score
from tools.scene.shopbench.director import DATA, ROOT

METHODS = ("gazelle", "page", "center")
SUMMARY = ROOT / "docs/shopbench-dev.json"


def study(root: Path = DATA) -> dict:
    runs = {name: root / "baselines" / f"{name}.json" for name in METHODS}
    result = score(runs, root=root, split="dev")
    audit = json.loads((root / "verified.json").read_bytes())
    if (
        not audit["decoded"]
        or audit["manifest_sha256"] != result["manifest_sha256"]
        or result["cases"] != audit["splits"]["dev"]
        or result != json.loads((root / "comparison.json").read_bytes())
    ):
        raise ValueError("Recheck the release and saved comparison before updating the dashboard.")

    def summary(group):
        first = group["gazelle"]
        row = dict(clips=first["cases"], eligible=first["gaze"]["eligible"])
        for name, record in group.items():
            g = record["gaze"]
            if g["assessed"] != row["clips"] or g["eligible"] != row["eligible"]:
                raise ValueError("Incomplete or inconsistent model run.")
            row[name] = {k: g[k] for k in ("hits", "answered", "false_away")}
        return row

    methods = result["methods"]
    return {
        "manifest_sha256": result["manifest_sha256"],
        "videos": audit["videos"],
        "shoppers": audit["shoppers"],
        "scenarios": audit["scenarios"],
        "pairs": audit["pairs"],
        "dev_shoppers": methods["gazelle"]["overall"]["shoppers"],
        "test": audit["splits"]["test"],
        "radius_px": result["radius_px"],
        "events": audit["events"],
        "sampled": audit["windows_on_12_ticks"],
        "overall": summary({k: m["overall"] for k, m in methods.items()}),
        "tags": {
            tag: summary({k: m["tags"][tag] for k, m in methods.items()})
            for tag in methods["gazelle"]["tags"]
        },
        "page_vs_gazelle": result["paired"]["page"]["gaze"],
    }


if __name__ == "__main__":
    SUMMARY.write_text(json.dumps(study(), indent=2) + "\n", encoding="utf-8", newline="\n")
    print(SUMMARY)
