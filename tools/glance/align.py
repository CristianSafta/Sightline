"""Replay the post-hoc alignment check with a smaller registration region."""

from tools.customer.trial import ROOT, dump, load, sha
from tools.glance import close


def results(data, root=ROOT):
    prior = load(root / "docs/glance.json")["answers"]
    analysis = {}
    for name, frames in data.items():
        summary = close.analytical(frames, prior)
        analysis[name] = {k: v["aligned"] for k, v in summary.items()}
    source = (root / "docs/glance-alignment.md").read_bytes().replace(b"\r\n", b"\n")
    return dict(
        protocol=sha(source), schema="sightline-glance-alignment/1", templates=data, summary=analysis
    )


def replay(root=ROOT):
    return results({region: close.local(root, region) for region in ("face", "brow")}, root)


if __name__ == "__main__":
    data = replay()
    path = ROOT / "docs/glance-alignment.json"
    dump(path, data)
    print(sha(path.read_bytes()))
