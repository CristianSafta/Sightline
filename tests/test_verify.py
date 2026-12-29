"""The maintainer command must not test stale assets or rely on real user settings."""

from scripts import verify


def test_isolated_environment(monkeypatch):
    for key in (
        "SIGHTLINE_TEST_HTML",
        "SIGHTLINE_HOME",
        "OPENAI_API_KEY",
        "OPENAI_ORG_ID",
        "SIGHTLINE_MODEL_DIR",
    ):
        monkeypatch.setenv(key, "fixture")
    env = verify.environment()
    assert not any(k.startswith("OPENAI_") for k in env)
    assert [k for k in env if k.startswith("SIGHTLINE_")] == ["SIGHTLINE_TEST_PYTHON"]


def test_new_browser_suites_are_included():
    fixtures = {
        p.stem.removesuffix(".spec")
        for p in (verify.ROOT / "e2e").glob("*.spec.ts")
        if "SIGHTLINE_TEST_HTML" in p.read_text(encoding="utf-8")
    }
    probes = {p.stem.removeprefix("check-") for p in (verify.ROOT / "scripts").glob("check-*.mjs")}
    assert fixtures == set(verify.OFFLINE_SPECS)
    actual = [
        cmd[1].removeprefix("scripts/check-").removesuffix(".mjs")
        for _, cmd in verify.plan(browser=True)
        if cmd[0] == "node" and cmd[1].startswith("scripts/check-")
    ]
    assert sorted(actual) == sorted(probes)
    assert {"cycle", "glb", "cues", "site", "track-video", "product-track"} <= probes
    steps = list(dict(verify.plan(browser=True)))
    assert (
        steps.index("Production UI")
        < steps.index("Offline file")
        < steps.index("Installed browser")
        < steps.index("Offline browser")
    )
    assert list(dict(verify.plan(browser=False))) == steps[: steps.index("Installed browser")]
    assert verify.HTML.parent == verify.OUT and verify.OUT.parent.name == ".local"
