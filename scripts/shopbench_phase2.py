"""Run ShopBench development trials using an already connected Sightline session.

Dry run by default. The serial ledger covers the pilot and all later requests.
No API credential is read or supplied by the benchmark script.
"""

import argparse
import json
import re
import time
from decimal import Decimal
from uuid import uuid4

import httpx

from scripts.shopbench_run import ROOT, _bind, _identity, _read_video, _receipt, _sha, select_cases
from sightline.encounters import cloud_protocol as stills
from sightline.encounters import native_protocol as video
from sightline.encounters.models import Reading

DATA = ROOT / "demo/shopbench"
OUT = ROOT / "output/shopbench/phase2"
SOURCE = "f9fa6398563fed905c99cf152fe494d889cec987a6d732b51670ae11a69d47b5"
ADAPT, DENSE, STILLS = "astra-video", "astra-video-dense", "astra-stills"
VERSIONS = {ADAPT: "encounter-video-v3", DENSE: "encounter-video-v3", STILLS: "encounter-stills-v2"}
CAP = Decimal("40")
# Video even at long context: 922k x $16/M + 10240 x $60/M, no implicit caching.
# All 3 stills passes: <=60 images at <=960x540, no tools, <=11264 output
# tokens. Allow 150k input tokens across these fixed requests.
RESERVE = {ADAPT: Decimal("15.37"), DENSE: Decimal("15.37"), STILLS: Decimal("1.66")}
BUFFER = Decimal("0.40")
FAMILIES = [
    ("two_misses_grip", "two_misses_return"),
    ("return_then_grip", "return_then_take"),
    ("seated_grip", "take"),
    ("turn_and_keep", "turn_and_return"),
]


def cases():
    raw = (DATA / "manifest.json").read_bytes()
    if _sha(raw) != SOURCE:
        raise ValueError("Budget applies only to the pinned ShopBench manifest.")
    return {c["id"]: c for c in select_cases(json.loads(raw)["cases"])}


def schedule(dev):
    """The order depends only on the design and expenditure, never the scores."""
    ids = {(c["shopper"], c["scenario"]): i for i, c in dev.items()}
    people = sorted({p for p, _ in ids})
    remaining = sorted({s for _, s in ids} - {s for f in FAMILIES for s in f} - {"browse", "look_away"})
    if len(ids) != 144 or len(people) != 6 or len(remaining) != 14:
        raise ValueError("Incomplete design.")
    core = []
    for group in (FAMILIES[:2], FAMILIES[2:]):
        for p in people:
            for a, b in group:
                pair = [ids[p, a], ids[p, b]]
                if not dev[pair[0]]["pair"] or dev[pair[0]]["pair"] != dev[pair[1]]["pair"]:
                    raise ValueError("Changed paired endings.")
                core.extend(pair)
    controls = [ids[p, s] for p in people for s in ("browse", "look_away")]
    extra = [
        ids[people[(k + offset) % 6], s]
        for offset in (0, 3, 1, 4, 2, 5)
        for k, s in enumerate(remaining)
    ]
    order = core + controls + extra
    pilot = [(m, clip) for clip in core[:2] for m in (ADAPT, DENSE, STILLS)]
    native = [(ADAPT, i) for i in core[2:]] + [(DENSE, i) for i in core[2:24]]
    return pilot, native + [(ADAPT, i) for i in order[48:]], [(STILLS, i) for i in order[2:]]


def protocols():
    examples = [video.body("file-demo", 10000, every_frame=d) for d in (False, True)]
    examples.append(stills.Packet("gaze", tuple(range(12)), (b"example",) * 12).body())
    hashes = {}
    for mode, req in zip(VERSIONS, examples, strict=True):
        cues = req["text"]["format"]["schema"]["$defs"]["look"]["properties"]["cue"]["enum"]
        version = stills.VERSION if mode == STILLS else video.VERSION
        if (
            version != VERSIONS[mode]
            or req["model"] != "gpt-6.3-astra"
            or req["service_tier"] != "default"
            or req["prompt_cache_options"] != {"mode": "explicit"}
            or "inferred" not in cues
            or "use cue inferred" not in json.dumps(req)
            or req["max_output_tokens"] > 10240
        ):
            raise ValueError("Review the Astra protocol and pricing before running.")
        hashes[mode] = _sha(json.dumps(req, sort_keys=True).encode())
    if sum(stills._LIMIT.values()) > 11264:
        raise ValueError("Review output limits.")
    return hashes


def identity(dev):
    raw = (DATA / "manifest.json").read_bytes()
    pilot, native, photos = schedule(dev)
    return {
        "manifest": SOURCE,
        "versions": VERSIONS,
        "cap": str(CAP),
        "reserve": {m: str(v) for m, v in RESERVE.items()},
        "buffer": str(BUFFER),
        "requests": protocols(),
        "pipelines": {m: _identity(m, raw) for m in VERSIONS},
        "pilot": [list(x) for x in pilot],
        "native": [list(x) for x in native],
        "stills": [list(x) for x in photos],
    }


def validate(reading, mode, case):
    reading.checked(case["duration_ms"], "astra")
    if (
        reading.version != VERSIONS[mode]
        or not re.fullmatch(r"gpt-6\.3-astra(-\d{4}-\d{2}-\d{2})?", reading.model)
        or any(s.state == "target" and not s.basis for s in reading.gaze)
        or (mode == STILLS) != (reading.video is None)
        or (reading.video and not reading.video.remote_deleted)
        or not reading.cost_usd
        or Decimal(str(reading.cost_usd)) > RESERVE[mode]
    ):
        raise ValueError("Stop and check usage, protocol and file deletion.")


def ledger(dev, root=OUT):
    rows = {}
    for mode in VERSIONS:
        for path in sorted((root / mode / "_status").glob("*.json")):
            row = json.loads(path.read_bytes())
            cid = path.stem
            if row["state"] not in ("complete", "partial"):
                raise ValueError(f"Unresolved paid attempt {mode}/{cid}. Check usage. Do not retry.")
            payload = (path.parents[1] / path.name).read_bytes()
            r = Reading.model_validate_json(payload)
            validate(r, mode, dev[cid])
            if (
                row["id"] != cid
                or row["sha256"] != dev[cid]["sha256"]
                or row["prediction_sha256"] != _sha(payload)
                or row["cost_usd"] != r.cost_usd
                or not row.get("retired")
            ):
                raise ValueError("Receipt, usage or local cleanup mismatch.")
            rows[mode, cid] = row
    if len({row["model"] for row in rows.values()}) > 1:
        raise ValueError("The resolved model changed.")
    return rows


def total(rows):
    return sum((Decimal(str(r["cost_usd"])) for r in rows.values()), Decimal(0))


def upcoming(plan, rows, pilot=False):
    spent = total(rows)
    for phase in ["pilot"] if pilot else ["pilot", "native", "stills"]:
        for mode, cid in plan[phase]:
            if (mode, cid) in rows:
                continue
            if spent + RESERVE[mode] + BUFFER <= CAP:
                return mode, cid
            if phase == "pilot":
                return None
            break
    return None


def call(client, method, path, **kwargs):
    reply = client.request(method, "/api/" + path, **kwargs)
    reply.raise_for_status()
    if reply.status_code != 204:
        return reply.json()


def opaque(value):
    if not re.fullmatch("[0-9a-f]{32}", value):
        raise ValueError("Bad report ID.")
    return value


def run_one(client, revision, mode, case, root=OUT, *, data=DATA, local_receipts=None):
    cid = case["id"]
    path = root / mode / f"{cid}.json"
    receipt = path.parent / "_status" / path.name
    source = _read_video(data, case)
    if path.exists() or receipt.exists():
        raise ValueError("Already attempted.")
    if local_receipts is None:
        local_receipts = OUT.parent / "phase1/page/_status"
    ref = json.loads((local_receipts / path.name).read_bytes())
    if ref["sha256"] != case["sha256"]:
        raise ValueError("Wrong Phase 1 input.")
    media = call(client, "POST", "uploads", files={"file": ("silent.mp4", source, "video/mp4")})
    mid = opaque(media["id"])
    if (
        media["digest"] != ref["normalized_sha256"]
        or media["duration_ms"] != case["duration_ms"]
        or (media["width"], media["height"]) != (960, 540)
    ):
        raise ValueError("Encoded movie differs from the Phase 1 input.")
    key = uuid4().hex
    title = "ShopBench temporary " + key[:12]
    body = {
        "media_id": mid,
        "request_key": key,
        "title": title,
        "local": False,
        "astra": True,
        "consent": True,
        "revision": revision,
        "astra_mode": "stills" if mode == STILLS else "video",
        "video_consent": mode != STILLS,
        "astra_every_frame": mode == DENSE,
    }
    row = {
        "state": "started",
        "id": cid,
        "sha256": case["sha256"],
        "normalized_sha256": media["digest"],
        "revision": revision,
        "job": body,
    }
    with receipt.open("x", encoding="utf-8") as f:
        json.dump(row, f)
    rid = opaque(call(client, "POST", "encounters", json=body)["id"])
    row["rid"] = rid
    _receipt(receipt, row)
    route = "encounters/" + rid
    while True:
        info = call(client, "GET", route)
        if (
            info["media_id"] != mid
            or info["id"] != rid
            or info["title"] != title
            or info["astra_mode"] != body["astra_mode"]
            or info["astra_every_frame"] != (mode == DENSE)
            or set(info["lanes"]) != {"astra"}
        ):
            raise ValueError("Unrecognized report.")
        lane = info["lanes"]["astra"]
        if lane["status"] not in ("queued", "running", "cancelling"):
            break
        time.sleep(1)
    if lane["status"] != "done":
        row.update(state="failed", error=lane["error"])
        _receipt(receipt, row)
        raise ValueError(f"Unresolved paid attempt {mode}/{cid}. Check this receipt before continuing.")
    reading = Reading.model_validate(lane["result"])
    payload = (reading.model_dump_json() + "\n").encode()
    with path.open("xb") as f:
        f.write(payload)
    row.update(
        state="partial" if not reading.gaze or reading.events is None else "complete",
        model=reading.model,
        version=reading.version,
        cost_usd=reading.cost_usd,
        prediction_sha256=_sha(payload),
        elapsed_ms=lane["elapsed_ms"],
        requests=reading.requests,
    )
    if reading.video:
        row["remote_deleted"] = reading.video.remote_deleted
    _receipt(receipt, row)
    validate(reading, mode, case)
    if path.read_bytes() != payload:
        raise ValueError("Could not confirm saved prediction.")
    # Retire only the freshly created temporary report after verifying our saved copy.
    call(client, "DELETE", route)
    row["retired"] = True
    _receipt(receipt, row)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--approve-paid", choices=("pilot", "study"))
    parser.add_argument(
        "--stop-after", type=int, help="Pause for audit at this total, including past readings"
    )
    args = parser.parse_args()
    dev = cases()
    plan = identity(dev)
    rows = ledger(dev)
    print(f"{len(dev)} dev, {len(rows)} readings, estimated USD {total(rows):.6f} of $40", flush=True)
    if not args.approve_paid:
        for case in dev.values():
            _read_video(DATA, case)
        print("Offline only. Verified inputs and contextual gaze protocols.")
        return
    with httpx.Client(
        base_url="http://127.0.0.1:8766",
        timeout=45,
        trust_env=False,
        follow_redirects=False,
        headers={"X-Sightline": "1"},
    ) as client:
        if call(client, "GET", "health").get("application") != "sightline":
            raise ValueError("Expected Sightline.")
        connection = call(client, "GET", "openai/connection")
        if connection["source"] == "none":
            raise ValueError("Connect OpenAI in Sightline.")
        plan["revision"] = connection["revision"]
        for mode, meta in plan["pipelines"].items():
            _bind(OUT / mode, meta)
        stamp = OUT / "_plan.json"
        if not stamp.exists():
            with stamp.open("x", encoding="utf-8") as f:
                json.dump(plan, f, indent=2)
        if plan != json.loads(stamp.read_bytes()):
            raise ValueError("Connection, protocol or schedule changed.")
        lock = OUT / "_in_progress"
        with lock.open("x") as f:
            f.write(str(time.time()))
        try:
            while True:
                rows = ledger(dev)
                job = upcoming(plan, rows, args.approve_paid == "pilot")
                if (
                    not job
                    or (OUT / "_pause").exists()
                    or (args.stop_after is not None and len(rows) >= args.stop_after)
                ):
                    print(f"Stopped at {len(rows)} readings, estimated USD {total(rows):.6f}.")
                    return
                mode, cid = job
                if call(client, "GET", "openai/connection") != connection:
                    raise ValueError("Connection changed.")
                print(f"{len(rows) + 1} {mode} {cid}", flush=True)
                result = run_one(client, plan["revision"], mode, dev[cid])
                rows[job] = result
                print(
                    f"{result['state']} {result['version']} {result['elapsed_ms'] / 1000:.1f}s "
                    f"USD {result['cost_usd']:.6f} cumulative {total(rows):.6f}",
                    flush=True,
                )
                if result["state"] == "partial":
                    print("Paused for review of the partial reading. No repeat will be submitted.")
                    return
        finally:
            lock.unlink()


if __name__ == "__main__":
    main()
